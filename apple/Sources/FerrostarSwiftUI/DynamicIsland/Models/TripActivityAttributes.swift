import ActivityKit
import CoreLocation
import FerrostarCoreFFI

@available(iOS 16.2, *)
struct TripActivityAttributes: ActivityAttributes {
    typealias ContentState = InstructionState

    struct InstructionState: Codable, Hashable {
        let instruction: VisualInstruction
        let distanceToNextManeuver: CLLocationDistance?
    }
}
