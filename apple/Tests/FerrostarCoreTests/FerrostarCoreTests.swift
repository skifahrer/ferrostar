import CoreLocation
import FerrostarCoreFFI
import SnapshotTesting
import XCTest
@testable import FerrostarCore

let errorBody = Data("""
{
    "error": "No valid authentication provided."
}
""".utf8)
let errorResponse = HTTPURLResponse(
    url: valhallaEndpointUrl,
    statusCode: 401,
    httpVersion: "HTTP/1.1",
    headerFields: ["Content-Type": "application/json"]
)!

// Mocked route
let mockGeom = [GeographicCoordinate(lat: 0, lng: 0), GeographicCoordinate(lat: 1, lng: 1)]
let instructionContent = VisualInstructionContent(
    text: "Sail straight",
    maneuverType: .depart,
    maneuverModifier: .straight,
    roundaboutExitDegrees: nil,
    laneInfo: nil,
    exitNumbers: []
)
let mockRoute = Route(
    geometry: mockGeom,
    bbox: BoundingBox(sw: mockGeom.first!, ne: mockGeom.last!),
    distance: 1,
    waypoints: mockGeom.map { Waypoint(coordinate: $0, kind: .break) },
    steps: [RouteStep(
        geometry: mockGeom,
        distance: 1,
        duration: 0,
        roadName: "foo road",
        exits: [],
        instruction: "Sail straight", // 🏴‍☠️⛵️
        visualInstructions: [VisualInstruction(
            primaryContent: instructionContent,
            secondaryContent: nil,
            subContent: nil,
            triggerDistanceBeforeManeuver: 42
        )],
        spokenInstructions: [],
        annotations: nil,
        incidents: [],
        drivingSide: .left,
        roundaboutExitNumber: nil
    )]
)

/// Mocked route adapters
let mockPOSTRouteAdapter = RouteAdapter(
    requestGenerator: MockPOSTRouteRequestGenerator(),
    responseParser: MockRouteResponseParser(routes: [mockRoute])
)

let mockGETRouteAdapter = RouteAdapter(
    requestGenerator: MockGETRouteRequestGenerator(),
    responseParser: MockRouteResponseParser(routes: [mockRoute])
)

private final class MockPOSTRouteRequestGenerator: RouteRequestGenerator {
    func generateRequest(userLocation _: UserLocation, waypoints _: [Waypoint]) throws -> RouteRequest {
        RouteRequest.httpPost(url: valhallaEndpointUrl.absoluteString, headers: [:], body: Data())
    }
}

private final class MockGETRouteRequestGenerator: RouteRequestGenerator {
    func generateRequest(userLocation _: UserLocation, waypoints _: [Waypoint]) throws -> RouteRequest {
        RouteRequest.httpGet(url: valhallaEndpointUrl.absoluteString, headers: [:])
    }
}

private final class MockRouteResponseParser: RouteResponseParser {
    private let routes: [Route]

    init(routes: [Route]) {
        self.routes = routes
    }

    func parseResponse(response _: Data) throws -> [Route] {
        routes
    }
}

/// CustomRouteProvider demo implementation.
///
/// This protocol is used for route generation that doesn't have a clear request/response pattern
/// (ex: local route generation).
private class MockCustomRouteProvider: CustomRouteProvider {
    private let routes: [Route]
    private let expectation: XCTestExpectation

    init(routes: [Route], expectation: XCTestExpectation) {
        self.routes = routes
        self.expectation = expectation
    }

    func getRoutes(userLocation _: UserLocation, waypoints _: [Waypoint]) async throws -> [Route] {
        expectation.fulfill()
        return routes
    }
}

final class FerrostarCoreTests: XCTestCase {
    func test401UnauthorizedRouteResponse() async throws {
        let mockSession = MockURLSession()
        mockSession.registerMock(
            forMethod: "POST",
            andURL: valhallaEndpointUrl,
            withData: errorBody,
            andResponse: errorResponse
        )

        let routeAdapter = RouteAdapter(
            requestGenerator: MockPOSTRouteRequestGenerator(),
            responseParser: MockRouteResponseParser(routes: [])
        )

        let core = FerrostarCore(
            routeAdapter: routeAdapter,
            locationProvider: SimulatedLocationProvider(),
            navigationControllerConfig: .init(
                waypointAdvance: .waypointWithinRange(100.0),
                stepAdvanceCondition: stepAdvanceManual(),
                arrivalStepAdvanceCondition: stepAdvanceManual(),
                routeDeviationTracking: .none,
                snappedLocationCourseFiltering: .raw
            ),
            networkSession: mockSession
        )

        do {
            // Tests that the core generates a request and attempts to process it, but throws due to the mocked network
            // layer
            _ = try await core.getRoutes(
                initialLocation: UserLocation(
                    coordinates: GeographicCoordinate(lat: 60.5347155, lng: -149.543469),
                    horizontalAccuracy: 0,
                    courseOverGround: nil,
                    timestamp: Date(),
                    speed: nil
                ),
                waypoints: [Waypoint(
                    coordinate: GeographicCoordinate(lat: 60.5349908, lng: -149.5485806),
                    kind: .break
                )]
            )
            XCTFail("Expected an error")
        } catch let FerrostarCoreError.httpStatusCode(statusCode) {
            XCTAssertEqual(statusCode, 401)
        }
    }

    @MainActor
    func test200MockPOSTRouteResponse() async throws {
        let mockSession = MockURLSession()
        mockSession.registerMock(
            forMethod: "POST",
            andURL: valhallaEndpointUrl,
            withData: Data(),
            andResponse: successfulJSONResponse
        )

        let core = FerrostarCore(
            routeAdapter: mockPOSTRouteAdapter,
            locationProvider: SimulatedLocationProvider(),
            navigationControllerConfig: .init(
                waypointAdvance: .waypointWithinRange(100.0),
                stepAdvanceCondition: stepAdvanceManual(),
                arrivalStepAdvanceCondition: stepAdvanceManual(),
                routeDeviationTracking: .none,
                snappedLocationCourseFiltering: .raw
            ),
            networkSession: mockSession
        )

        // Tests that the core generates a request and then the mocked parser returns the expected routes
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
        assertSnapshot(of: routes, as: .dump)
    }

    @MainActor
    func test200MockGETRouteResponse() async throws {
        let mockSession = MockURLSession()
        mockSession.registerMock(
            forMethod: "GET",
            andURL: valhallaEndpointUrl,
            withData: Data(),
            andResponse: successfulJSONResponse
        )

        let core = FerrostarCore(
            routeAdapter: mockGETRouteAdapter,
            locationProvider: SimulatedLocationProvider(),
            navigationControllerConfig: .init(
                waypointAdvance: .waypointWithinRange(100.0),
                stepAdvanceCondition: stepAdvanceManual(),
                arrivalStepAdvanceCondition: stepAdvanceManual(),
                routeDeviationTracking: .none,
                snappedLocationCourseFiltering: .raw
            ),
            networkSession: mockSession
        )

        // Tests that the core generates a request and then the mocked parser returns the expected routes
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
        assertSnapshot(of: routes, as: .dump)
    }

    @MainActor
    func testValhallaCostingOptionsJSON() async throws {
        let mockSession = MockURLSession()
        mockSession.registerMock(
            forMethod: "POST",
            andURL: valhallaEndpointUrl,
            withData: sampleRouteData,
            andResponse: successfulJSONResponse
        )

        // The main feature of this test is that it uses this constructor,
        // which can throw, and similarly getRoutes may not always work with invalid input
        let core = try FerrostarCore(
            wellKnownRouteProvider: .valhalla(
                endpointUrl: valhallaEndpointUrl.absoluteString,
                profile: "low_speed_vehicle"
            )
            .withJsonOptions(options: ["costing_options": ["low_speed_vehicle": ["vehicle_type": "golf_cart"]]]),
            locationProvider: SimulatedLocationProvider(),
            navigationControllerConfig: .init(
                waypointAdvance: .waypointWithinRange(100.0),
                stepAdvanceCondition: stepAdvanceManual(),
                arrivalStepAdvanceCondition: stepAdvanceManual(),
                routeDeviationTracking: .none,
                snappedLocationCourseFiltering: .raw
            ),
            networkSession: mockSession
        )

        // Tests that the core generates a request and then the mocked parser returns the expected routes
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

        // Redact the annotations in each RouteStep: no strategy parses them yet.
        let final = routes.map { route in
            var route = route
            let newSteps = route.steps.map { step in
                var step = step
                step.annotations = nil
                return step
            }
            route.steps = newSteps
            return route
        }

        assertSnapshot(of: final, as: .dump)
    }

    @MainActor
    func testCustomRouteProvider() async throws {
        let expectation = expectation(description: "The custom route provider should be called once")
        let mockSession = MockURLSession()
        let mockCustomRouteProvider = MockCustomRouteProvider(routes: [mockRoute], expectation: expectation)

        let core = FerrostarCore(
            customRouteProvider: mockCustomRouteProvider,
            locationProvider: SimulatedLocationProvider(),
            navigationControllerConfig: .init(
                waypointAdvance: .waypointWithinRange(100.0),
                stepAdvanceCondition: stepAdvanceManual(),
                arrivalStepAdvanceCondition: stepAdvanceManual(),
                routeDeviationTracking: .none,
                snappedLocationCourseFiltering: .raw
            ),
            networkSession: mockSession
        )

        // Tests that the core is able to call the custom route provider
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
        assertSnapshot(of: routes, as: .dump)

        await fulfillment(of: [expectation], timeout: 1.0)
    }
}
