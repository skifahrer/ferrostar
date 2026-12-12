import CoreLocation
import FerrostarCoreFFI
import XCTest
@testable import FerrostarCore

final class FerrostarCoreNavigationTests: XCTestCase {
    /// 43 Off the route, the delegate picks the corrective action and receives the new routes.
    func testCustomRouteDeviationHandler() async throws {
        let routeDeviationCallbackExp =
            expectation(description: "The delegate should receive a callback that the user has deviated from the route")
        routeDeviationCallbackExp.expectedFulfillmentCount = 1

        let loadedAltRoutesExp =
            expectation(description: "The delegate should receive a callback when alternative routes are loaded")
        loadedAltRoutesExp.expectedFulfillmentCount = 1

        let locationProvider = SimulatedLocationProvider()

        let mockSession = MockURLSession()
        mockSession.registerMock(
            forMethod: "POST",
            andURL: valhallaEndpointUrl,
            withData: Data(),
            andResponse: successfulJSONResponse
        )

        let core = FerrostarCore(
            routeAdapter: mockPOSTRouteAdapter,
            locationProvider: locationProvider,
            navigationControllerConfig: .init(
                waypointAdvance: .waypointWithinRange(100.0),
                stepAdvanceCondition: stepAdvanceManual(),
                arrivalStepAdvanceCondition: stepAdvanceManual(),
                routeDeviationTracking: .none,
                snappedLocationCourseFiltering: .raw
            ),
            networkSession: mockSession
        )

        let delegate = DeviationDelegate(
            routeDeviationCallbackExp: routeDeviationCallbackExp,
            loadedAltRoutesExp: loadedAltRoutesExp
        )
        core.delegate = delegate

        let routes = try await core.getRoutes(
            initialLocation: UserLocation(
                coordinates: GeographicCoordinate(lat: 60.5347155, lng: -149.543469),
                horizontalAccuracy: 0,
                courseOverGround: nil,
                timestamp: Date(),
                speed: nil
            ),
            waypoints: [Waypoint(coordinate: GeographicCoordinate(lat: 60.5349908, lng: -149.5485806), kind: .break)]
        )

        locationProvider.lastLocation = CLLocation(latitude: 0, longitude: 0).userLocation
        let config = offRouteConfig()

        try core.startNavigation(route: XCTUnwrap(routes.first), config: config)

        await fulfillment(of: [routeDeviationCallbackExp], timeout: 1.0)
        await fulfillment(of: [loadedAltRoutesExp], timeout: 1.0)

        // At this point, there is a brief window where the delegate call loading alternate routes has completed,
        // but the state is still updating. This is a quick hack to fix the tests
        // in the absence of something more reliable.
        try? await Task.sleep(nanoseconds: NSEC_PER_SEC / 10)

        XCTAssert(core.state?.isCalculatingNewRoute == false, "Expected to no longer be calculating a new route")
    }

    /// 43 The recorder keeps the events of a navigation session.
    /// NOTE: This test mirrors the iOS code sample in guide/src/session-recording.md.
    /// If the recording API surface changes here, update the guide accordingly and
    /// re-run `mdbook build` from `guide/`.
    @MainActor
    func testRecordingCapturesNavigationEvents() throws {
        let config = SwiftNavigationControllerConfig(
            waypointAdvance: .waypointWithinRange(100.0),
            stepAdvanceCondition: stepAdvanceManual(),
            arrivalStepAdvanceCondition: stepAdvanceManual(),
            routeDeviationTracking: .none,
            snappedLocationCourseFiltering: .raw
        )
        let recorder = NavigationRecorder(route: mockRoute, config: config.ffiValue)

        let locationProvider = SimulatedLocationProvider()
        locationProvider.lastLocation = try UserLocation(
            coordinates: XCTUnwrap(mockGeom.first),
            horizontalAccuracy: 5,
            courseOverGround: nil,
            timestamp: Date(),
            speed: nil
        )

        let core = FerrostarCore(
            routeAdapter: mockGETRouteAdapter,
            locationProvider: locationProvider,
            navigationControllerConfig: config,
            networkSession: MockURLSession(),
            configureSessionBuilder: { $0.withRecorder(recorder) }
        )

        try core.startNavigation(route: mockRoute)

        // Push a subsequent location update so the recorder captures more than
        // just the initial state.
        locationProvider.lastLocation = try UserLocation(
            coordinates: XCTUnwrap(mockGeom.last),
            horizontalAccuracy: 5,
            courseOverGround: nil,
            timestamp: Date(),
            speed: nil
        )

        let json = try recorder.getRecordingJson()
        XCTAssertFalse(json.isEmpty)
        XCTAssertTrue(json.contains("\"events\""), "Recording JSON should contain an events array")
        XCTAssertFalse(recorder.getEvents().isEmpty, "Recorder should have captured at least one event")
    }

    /// A config whose detector puts the user 42 m off the route at every location.
    private func offRouteConfig() -> SwiftNavigationControllerConfig {
        SwiftNavigationControllerConfig(
            waypointAdvance: .waypointWithinRange(100.0),
            stepAdvanceCondition: stepAdvanceDistanceEntryAndExit(
                distanceToEndOfStep: 10,
                distanceAfterEndOfStep: 2,
                minimumHorizontalAccuracy: 32
            ),
            arrivalStepAdvanceCondition: stepAdvanceDistanceToEndOfStep(distance: 10, minimumHorizontalAccuracy: 32),
            routeDeviationTracking: .custom(detector: { _, _ in
                // Pretend that the user is always off route
                .deviation(kind: .completelyOffRoute(deviationFromRouteLine: 42))
            }),
            snappedLocationCourseFiltering: .raw
        )
    }
}

private final class DeviationDelegate: FerrostarCoreDelegate {
    private let routeDeviationCallbackExp: XCTestExpectation
    private let loadedAltRoutesExp: XCTestExpectation

    init(routeDeviationCallbackExp: XCTestExpectation, loadedAltRoutesExp: XCTestExpectation) {
        self.routeDeviationCallbackExp = routeDeviationCallbackExp
        self.loadedAltRoutesExp = loadedAltRoutesExp
    }

    func core(_: FerrostarCore, didStartWith _: FerrostarCoreFFI.Route) {}

    func core(
        _: FerrostarCore,
        correctiveActionForDeviation deviation: DeviationKind,
        remainingWaypoints waypoints: [Waypoint]
    ) -> CorrectiveAction {
        if case let .completelyOffRoute(deviationFromRouteLine: meters) = deviation {
            XCTAssertEqual(meters, 42)
        } else {
            XCTFail("Expected completelyOffRoute deviation")
        }
        routeDeviationCallbackExp.fulfill()
        return .getNewRoutes(waypoints: waypoints)
    }

    func core(_ core: FerrostarCore, loadedAlternateRoutes routes: [Route]) {
        XCTAssert(core.state?
            .isCalculatingNewRoute == true,
            "Expected to be calculating new route") // We are still calculating until this method completes
        XCTAssert(!routes.isEmpty, "Expected to receive at least one route")
        loadedAltRoutesExp.fulfill()
    }
}
