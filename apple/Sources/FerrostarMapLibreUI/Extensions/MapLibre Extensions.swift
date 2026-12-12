import FerrostarCore
import Foundation
import MapLibre

extension NavigationState {
    var routePolyline: MLNPolyline {
        MLNPolylineFeature(coordinates: routeGeometry.map(\.clLocationCoordinate2D))
    }

    var remainingRoutePolyline: MLNPolyline {
        // The whole route: nothing here knows how far along it the user is.
        MLNPolylineFeature(coordinates: routeGeometry.map(\.clLocationCoordinate2D))
    }
}
