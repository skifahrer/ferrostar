import CoreLocation
import FerrostarCoreFFI
import Foundation

/// This is the entrypoint for end users of Ferrostar on iOS, and is responsible
/// for "driving" the navigation with location updates and other events.
///
/// The usual flow is for callers to configure an instance of the core, set a ``delegate``,
/// and reuse the instance for as long as it makes sense (necessarily somewhat app-specific).
/// You can first call ``getRoutes(initialLocation:waypoints:)``
/// to fetch a list of possible routes asynchronously. After selecting a suitable route (either interactively by the
/// user, or programmatically), call ``startNavigation(route:config:)`` to start a session.
///
/// NOTE: it is the responsibility of the caller to ensure that the location provider is authorized to get
/// live user location with high precision.
@objc public class FerrostarCore: NSObject {
    /// The delegate which will receive Ferrostar core events.
    public weak var delegate: FerrostarCoreDelegate?

    /// The spoken instruction observer; responsible for text-to-speech announcements.
    public let spokenInstructionObserver: SpokenInstructionObserver

    /// The minimum time to wait before initiating another route recalculation.
    ///
    /// This matters in the case that a user is off route, the framework calculates a new route,
    /// and the user is determined to still be off the new route.
    /// This adds a minimum delay (default 5 seconds).
    public var minimumTimeBeforeRecalculation: TimeInterval = 5

    /// The minimum distance (in meters) the user must move before performing another route recalculation.
    ///
    /// This ensures that, while the user remains off the route, we don't keep triggering useless recalculations.
    public var minimumMovementBeforeRecalculation = CLLocationDistance(50)

    /// The observable state of the model (for easy binding in SwiftUI views).
    @Published private var coreNavState: NavState?
    @Published public private(set) var state: NavigationState?
    @Published public private(set) var route: Route?

    public let annotation: (any AnnotationPublishing)?
    public let widgetProvider: WidgetProviding?

    private let networkSession: URLRequestLoading
    private let routeProvider: RouteProvider
    private let locationProvider: LocationProviding

    private let sessionBuilder: FerrostarSessionBuilder
    private var navigationSession: NavigationSession?

    private var routeRequestInFlight = false
    private var lastAutomaticRecalculation: Date?
    private var lastLocation: UserLocation?
    // The last location from which we triggered a recalculation
    private var lastRecalculationLocation: UserLocation?
    private var recalculationTask: Task<Void, Never>?
    private var queuedUtteranceIDs: Set<UUID> = Set()

    public init(
        routeProvider: RouteProvider,
        locationProvider: LocationProviding,
        sessionBuilder: FerrostarSessionBuilder,
        networkSession: URLRequestLoading,
        annotation: (any AnnotationPublishing)? = nil,
        spokenInstructionObserver: SpokenInstructionObserver =
            .initAVSpeechSynthesizer(), // Set up the a standard Apple AV Speech Synth.
        widgetProvider: WidgetProviding? = nil
    ) {
        self.routeProvider = routeProvider
        self.locationProvider = locationProvider
        self.networkSession = networkSession
        self.annotation = annotation
        self.spokenInstructionObserver = spokenInstructionObserver
        self.widgetProvider = widgetProvider

        self.sessionBuilder = sessionBuilder

        super.init()

        // Location provider setup
        locationProvider.delegate = self

        // Annotation publisher setup
        self.annotation?.configure($state)
    }

    /// Tries to get routes visiting one or more waypoints starting from the initial location.
    ///
    /// Success and failure are communicated via ``delegate`` methods.
    public func getRoutes(initialLocation: UserLocation, waypoints: [Waypoint]) async throws
        -> [Route]
    {
        routeRequestInFlight = true

        defer {
            routeRequestInFlight = false
        }

        switch routeProvider {
        case let .customProvider(provider):
            return try await provider.getRoutes(userLocation: initialLocation, waypoints: waypoints)
        case let .routeAdapter(routeAdapter):
            let routeRequest = try routeAdapter.generateRequest(
                userLocation: initialLocation,
                waypoints: waypoints
            )

            let urlRequest = try routeRequest.urlRequest
            let (data, response) = try await networkSession.loadData(with: urlRequest)

            if let res = response as? HTTPURLResponse, res.statusCode < 200 || res.statusCode >= 300 {
                throw FerrostarCoreError.httpStatusCode(res.statusCode)
            } else {
                return try routeAdapter.parseResponse(response: data)
            }
        }
    }

    /// Starts navigation with the given route. Any previous navigation session is dropped.
    ///
    /// - Parameters:
    ///   - route: The route to navigate.
    ///   - userLocation: The user's location. This should be as close to the users location and the start of the route
    /// as possible. If the location is too stale, the user may be almost immediately flagged as off the route,
    /// triggering a recalculation.
    /// If this parameter is `nil`, the last location will be obtained from the configured location provider
    /// automatically.
    /// If no location is available, this method will throw an exception.
    ///   - config: Override the configuration for the navigation session. This was provided on init.
    public func startNavigation(
        route: Route,
        userLocation: UserLocation? = nil,
        config: SwiftNavigationControllerConfig? = nil
    ) throws {
        // This is technically possible, so we need to check and throw, but
        // it should be rather difficult to get a location fix, get a route,
        // and then somehow this property go nil again.
        guard let location = userLocation ?? locationProvider.lastLocation else {
            throw FerrostarCoreError.userLocationUnknown
        }

        // Create the navigation session.
        let navigationSession = sessionBuilder.build(for: route, with: config?.ffiValue)
        self.navigationSession = navigationSession

        locationProvider.startUpdating()

        self.route = route

        let navState = navigationSession.getInitialState(location: location)
        coreNavState = navState
        state = NavigationState(
            navState: navState,
            routeGeometry: route.geometry
        )

        DispatchQueue.main.async {
            self.update(navState, location: location)
        }
    }

    /// Resumes a previously started navigation session from the last known state.
    ///
    /// **Important! This feature is experimental and may exhibit unexpected behavior. Please
    /// report any issues you encounter to help us improve it.**
    ///
    /// - Parameter userLocation: The user's current location.
    public func resumeNavigation(
        userLocation: UserLocation? = nil
    ) throws {
        // This is technically possible, so we need to check and throw, but
        // it should be rather difficult to get a location fix, get a route,
        // and then somehow this property go nil again.
        guard let location = userLocation ?? locationProvider.lastLocation else {
            throw FerrostarCoreError.userLocationUnknown
        }

        let resumed = try sessionBuilder.buildResumedSession()
        let (navigationSession, route, navState) = (resumed.session, resumed.route, resumed.navState)
        self.navigationSession = navigationSession

        locationProvider.startUpdating()

        self.route = route

        coreNavState = navState
        state = NavigationState(
            navState: navState,
            routeGeometry: route.geometry
        )

        DispatchQueue.main.async {
            self.update(navState, location: location)
        }
    }

    public func advanceToNextStep() {
        guard let session = navigationSession, let state = coreNavState, let lastLocation
        else {
            return
        }

        let newState = session.advanceToNextStep(state: state)
        update(newState, location: lastLocation)
    }

    /// Stops navigation and stops requesting location updates (to save battery).
    public func stopNavigation() {
        navigationSession = nil
        route = nil
        state = nil
        queuedUtteranceIDs.removeAll()
        locationProvider.stopUpdating()
        spokenInstructionObserver.stopAndClearQueue()
        widgetProvider?.terminate()
        lastRecalculationLocation = nil
    }

    /// Internal state update.
    ///
    /// You should call this rather than setting properties directly
    private func update(_ state: NavState, location: UserLocation) {
        DispatchQueue.main.async {
            self.coreNavState = state
            self.state?.tripState = state.tripState

            switch state.tripState {
            case .idle:
                break
            case let .navigating(
                currentStepGeometryIndex: _,
                userLocation: _,
                snappedUserLocation: _,
                remainingSteps: _,
                remainingWaypoints: remainingWaypoints,
                progress: tripProgress,
                summary: _,
                deviation: deviation,
                visualInstruction: visualInstruction,
                spokenInstruction: spokenInstruction,
                annotationJson: _
            ):
                if case let .deviation(kind: kind) = deviation {
                    self.correct(kind, remainingWaypoints: remainingWaypoints, location: location)
                }
                self.announce(spokenInstruction, visualInstruction: visualInstruction, tripProgress: tripProgress)
            case .complete:
                // End the widget session if the route is completed, regardless of whether stop is called.
                // This avoids a dangling LiveActivity the user must close.
                self.widgetProvider?.terminate()
            }
        }
    }

    /// Asks the delegate what to do about a deviation, unless a recalculation is too soon.
    private func correct(_ kind: DeviationKind, remainingWaypoints: [Waypoint], location: UserLocation) {
        guard !routeRequestInFlight, // We can't have a request in flight already
              // Ensure a minimum cool down before a new route fetch
              lastAutomaticRecalculation?.timeIntervalSinceNow ?? -TimeInterval
                  .greatestFiniteMagnitude < -minimumTimeBeforeRecalculation,
              // Don't recalculate again if the user hasn't moved much
              lastRecalculationLocation?.clLocation
                  .distance(from: location.clLocation) ?? .greatestFiniteMagnitude
                  > minimumMovementBeforeRecalculation
        else {
            return
        }

        switch delegate?.core(
            self,
            correctiveActionForDeviation: kind,
            remainingWaypoints: remainingWaypoints
        ) ?? .getNewRoutes(waypoints: remainingWaypoints) {
        case .doNothing:
            break
        case let .getNewRoutes(waypoints):
            recalculate(from: location, waypoints: waypoints)
        }
    }

    /// Fetches new routes from `location`, handing them to the delegate or navigating the first.
    private func recalculate(from location: UserLocation, waypoints: [Waypoint]) {
        state?.isCalculatingNewRoute = true
        lastRecalculationLocation = location
        recalculationTask = Task {
            do {
                let routes = try await self.getRoutes(
                    initialLocation: location,
                    waypoints: waypoints
                )
                if let delegate = self.delegate {
                    delegate.core(self, loadedAlternateRoutes: routes)
                } else if let route = routes.first {
                    // Default behavior when no delegate is assigned:
                    // accept the first route, as this is what most users want when they go off route.
                    try self.startNavigation(route: route)
                }
            } catch {
                // Do nothing; this exists to enable us to run what amounts to an "async defer"
            }

            await MainActor.run {
                self.lastAutomaticRecalculation = Date()
                self.state?.isCalculatingNewRoute = false
            }
        }
    }

    /// Speaks an instruction not yet queued and updates the dynamic island.
    private func announce(
        _ spokenInstruction: SpokenInstruction?,
        visualInstruction: VisualInstruction?,
        tripProgress: TripProgress
    ) {
        var spokenInstructionToAlert: SpokenInstruction?
        if let spokenInstruction,
           !queuedUtteranceIDs.contains(spokenInstruction.utteranceId)
        {
            queuedUtteranceIDs.insert(spokenInstruction.utteranceId)

            // Only set the spoken instruction to alert when it's queued here.
            // Otherwise we'll ignore it.
            spokenInstructionToAlert = spokenInstruction

            // This should not happen on the main queue as it can block
            DispatchQueue.global(qos: .default).async {
                self.spokenInstructionObserver.spokenInstructionTriggered(spokenInstruction)
            }
        }

        // Update the dynamic island if it's being used.
        if let visualInstruction {
            widgetProvider?.update(
                visualInstruction: visualInstruction,
                spokenInstruction: spokenInstructionToAlert,
                tripProgress: tripProgress
            )
        }
    }
}

extension FerrostarCore: LocationManagingDelegate {
    public func locationManager(_: LocationProviding, didUpdateLocations locations: [UserLocation]) {
        guard let location = locations.last,
              let navState = coreNavState,
              let newState = navigationSession?.updateUserLocation(
                  location: location, state: navState
              )
        else {
            return
        }

        lastLocation = location

        update(newState, location: location)
    }

    public func locationManager(_: LocationProviding, didUpdateHeading _: Heading) {
        // The trip state keeps no heading.
    }

    public func locationManager(_: LocationProviding, didFailWithError _: Error) {
        // Ignored: the app asks for the location permissions before it starts location updates.
    }
}
