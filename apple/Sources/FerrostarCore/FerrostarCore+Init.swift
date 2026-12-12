import FerrostarCoreFFI
import Foundation

public extension FerrostarCore {
    /// Initializes a core instance with the given parameters.
    ///
    /// This designated initializer is the most flexible, but the convenience ones may be easier to use.
    /// for common configurations.
    ///
    /// - Parameters:
    ///   - routeProvider: The route provider is responsible for fetching routes from a server or locally.
    ///   - locationProvider: The location provider is responsible for tracking the user's location for navigation trip
    /// updates.
    ///   - navigationControllerConfig: Configure the behavior of the navigation controller.
    ///   - networkSession: The network session to run route fetches on. A custom ``RouteProvider`` may not use this.
    ///   - annotation: An implementation of the annotation publisher that transforms custom annotation JSON into
    /// published values of defined swift types.
    ///   - configureSessionBuilder: Optional hook to attach observers (e.g. a `NavigationRecorder`, caching, or custom
    /// observers) to the session builder before it is installed.
    /// See ``FerrostarSessionBuilder``.
    convenience init(
        routeProvider: RouteProvider,
        locationProvider: LocationProviding,
        navigationControllerConfig: SwiftNavigationControllerConfig,
        networkSession: URLRequestLoading,
        annotation: (any AnnotationPublishing)? = nil,
        spokenInstructionObserver: SpokenInstructionObserver =
            .initAVSpeechSynthesizer(), // Set up the a standard Apple AV Speech Synth.
        widgetProvider: WidgetProviding? = nil,
        configureSessionBuilder: ((FerrostarSessionBuilder) -> FerrostarSessionBuilder)? = nil
    ) {
        let baseBuilder = FerrostarSessionBuilder(config: navigationControllerConfig)
        let sessionBuilder = configureSessionBuilder?(baseBuilder) ?? baseBuilder

        self.init(
            routeProvider: routeProvider,
            locationProvider: locationProvider,
            sessionBuilder: sessionBuilder,
            networkSession: networkSession,
            annotation: annotation,
            spokenInstructionObserver: spokenInstructionObserver,
            widgetProvider: widgetProvider
        )
    }

    /// Initializes a core instance for a well-known API accessed over HTTP.
    /// This convenience initializer provides easy access for any built-in route provider.
    ///
    /// - Parameters
    ///   - routingEngine: The configuration for a well-known routing engine.
    ///   - navigationControllerConfig: Configuration of the navigation session.
    ///   - options: A dictionary of options to include in the request. The Valhalla request generator sets several
    /// automatically (like `format`), but this lets you add arbitrary options so you can access the full API.
    ///   - networkSession: The network session to use. Don't set this unless you need to replace the networking stack
    /// (ex: for testing).
    ///   - annotation: An implementation of the annotation publisher that transforms custom annotation JSON into
    /// published values of defined swift types.
    convenience init(
        wellKnownRouteProvider: WellKnownRouteProvider,
        locationProvider: LocationProviding,
        navigationControllerConfig: SwiftNavigationControllerConfig,
        networkSession: URLRequestLoading = URLSession.shared,
        annotation: (any AnnotationPublishing)? = nil,
        spokenInstructionObserver: SpokenInstructionObserver =
            .initAVSpeechSynthesizer(),
        widgetProvider: WidgetProviding? = nil,
        configureSessionBuilder: ((FerrostarSessionBuilder) -> FerrostarSessionBuilder)? = nil
    ) throws {
        let adapter = try RouteAdapter.fromWellKnownRouteProvider(
            wellKnownRouteProvider: wellKnownRouteProvider
        )
        self.init(
            routeProvider: .routeAdapter(adapter),
            locationProvider: locationProvider,
            navigationControllerConfig: navigationControllerConfig,
            networkSession: networkSession,
            annotation: annotation,
            spokenInstructionObserver: spokenInstructionObserver,
            widgetProvider: widgetProvider,
            configureSessionBuilder: configureSessionBuilder
        )
    }

    convenience init(
        routeAdapter: RouteAdapterProtocol,
        locationProvider: LocationProviding,
        navigationControllerConfig: SwiftNavigationControllerConfig,
        networkSession: URLRequestLoading = URLSession.shared,
        annotation: (any AnnotationPublishing)? = nil,
        spokenInstructionObserver: SpokenInstructionObserver =
            .initAVSpeechSynthesizer(),
        widgetProvider: WidgetProviding? = nil,
        configureSessionBuilder: ((FerrostarSessionBuilder) -> FerrostarSessionBuilder)? = nil
    ) {
        self.init(
            routeProvider: .routeAdapter(routeAdapter),
            locationProvider: locationProvider,
            navigationControllerConfig: navigationControllerConfig,
            networkSession: networkSession,
            annotation: annotation,
            spokenInstructionObserver: spokenInstructionObserver,
            widgetProvider: widgetProvider,
            configureSessionBuilder: configureSessionBuilder
        )
    }

    convenience init(
        customRouteProvider: CustomRouteProvider,
        locationProvider: LocationProviding,
        sessionBuilder: FerrostarSessionBuilder,
        networkSession: URLRequestLoading = URLSession.shared,
        annotation: (any AnnotationPublishing)? = nil,
        spokenInstructionObserver: SpokenInstructionObserver =
            .initAVSpeechSynthesizer(),
        widgetProvider: WidgetProviding? = nil
    ) {
        self.init(
            routeProvider: .customProvider(customRouteProvider),
            locationProvider: locationProvider,
            sessionBuilder: sessionBuilder,
            networkSession: networkSession,
            annotation: annotation,
            spokenInstructionObserver: spokenInstructionObserver,
            widgetProvider: widgetProvider
        )
    }

    convenience init(
        customRouteProvider: CustomRouteProvider,
        locationProvider: LocationProviding,
        navigationControllerConfig: SwiftNavigationControllerConfig,
        networkSession: URLRequestLoading = URLSession.shared,
        annotation: (any AnnotationPublishing)? = nil,
        spokenInstructionObserver: SpokenInstructionObserver =
            .initAVSpeechSynthesizer(),
        widgetProvider: WidgetProviding? = nil,
        configureSessionBuilder: ((FerrostarSessionBuilder) -> FerrostarSessionBuilder)? = nil
    ) {
        self.init(
            routeProvider: .customProvider(customRouteProvider),
            locationProvider: locationProvider,
            navigationControllerConfig: navigationControllerConfig,
            networkSession: networkSession,
            annotation: annotation,
            spokenInstructionObserver: spokenInstructionObserver,
            widgetProvider: widgetProvider,
            configureSessionBuilder: configureSessionBuilder
        )
    }
}
