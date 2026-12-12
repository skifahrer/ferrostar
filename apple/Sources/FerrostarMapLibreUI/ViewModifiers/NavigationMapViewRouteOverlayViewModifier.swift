import FerrostarCore
import FerrostarSwiftUI
import MapLibreSwiftDSL
import SwiftUI

// MARK: - Navigation Route Overlay Config

public struct NavigationMapViewRouteOverlayConfig {
    let routeOverlay: (NavigationState?) -> any StyleLayerCollection

    @MapViewContentBuilder static func `default`(_ navigationState: NavigationState?) -> some StyleLayerCollection {
        if let routePolyline = navigationState?.routePolyline {
            RouteStyleLayer(polyline: routePolyline,
                            identifier: "route-polyline",
                            style: TravelledRouteStyle())
        }

        if let remainingRoutePolyline = navigationState?.remainingRoutePolyline {
            RouteStyleLayer(polyline: remainingRoutePolyline,
                            identifier: "remaining-route-polyline")
        }
    }
}

private struct NavigationMapViewRouteOverlayConfigKey: EnvironmentKey {
    static var defaultValue: NavigationMapViewRouteOverlayConfig = .init { navigationState in
        NavigationMapViewRouteOverlayConfig.default(navigationState)
    }
}

public extension EnvironmentValues {
    var navigationMapViewRouteOverlayConfig: NavigationMapViewRouteOverlayConfig {
        get { self[NavigationMapViewRouteOverlayConfigKey.self] }
        set { self[NavigationMapViewRouteOverlayConfigKey.self] = newValue }
    }
}

// MARK: - Navigation Map Content Insets Modifier

private struct NavigationMapViewRouteOverlayModifier: ViewModifier {
    let routeOverlay: ((NavigationState?) -> any StyleLayerCollection)?

    func body(content: Content) -> some View {
        content
            .transformEnvironment(\.navigationMapViewRouteOverlayConfig) { config in
                // Merge new configuration with existing, prioritizing new values
                config = NavigationMapViewRouteOverlayConfig(
                    routeOverlay: routeOverlay ?? config.routeOverlay
                )
            }
    }
}

// MARK: - View Extensions

public extension View {
    /// Override the map view's route polyline overlay.
    ///
    /// - Parameter routeOverlay: The MapView content builder that produces the NavigationMapView's route overlay.
    /// - Returns: A modified view hierarchy.
    func navigationMapViewRouteOverlay(
        @MapViewContentBuilder routeOverlay: @escaping ((NavigationState?) -> some StyleLayerCollection)
    ) -> some View {
        modifier(NavigationMapViewRouteOverlayModifier(
            routeOverlay: routeOverlay
        ))
    }
}
