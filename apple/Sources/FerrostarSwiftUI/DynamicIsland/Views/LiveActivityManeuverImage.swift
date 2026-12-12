import SwiftUI

@available(iOS 16.2, *)
struct LiveActivityManeuverImage: View {
    let state: TripActivityAttributes.ContentState

    var body: some View {
        if let maneuverType = state.instruction.primaryContent.maneuverType {
            ManeuverImage(
                maneuverType: maneuverType,
                maneuverModifier: state.instruction.primaryContent.maneuverModifier
            )
        } else {
            Image(systemName: "location.north.line.fill")
        }
    }
}

@available(iOS 16.2, *)
#Preview {
    LiveActivityManeuverImage(
        state: .init(
            instruction: VisualInstructionFactory().build(),
            distanceToNextManeuver: 123
        )
    )
}

@available(iOS 16.2, *)
#Preview("minimal") {
    VStack {
        LiveActivityManeuverImage(
            state: .init(
                instruction: VisualInstructionFactory().build(),
                distanceToNextManeuver: 123
            )
        )
        .frame(width: 24, height: 24)
    }
}
