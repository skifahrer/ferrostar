import FerrostarCoreFFI
import Foundation

protocol TestFixtureFactory {
    associatedtype Output
    func build(_ index: Int) -> Output
}

extension TestFixtureFactory {
    func buildMany(_ count: Int) -> [Output] {
        (0 ... count).map { build($0) }
    }
}

struct VisualInstructionContentFactory: TestFixtureFactory {
    var textBuilder: (Int) -> String = { index in RoadNameFactory().build(index) }
    func text(_ builder: @escaping (Int) -> String) -> Self {
        var copy = self
        copy.textBuilder = builder
        return copy
    }

    func build(_ index: Int = 0) -> VisualInstructionContent {
        VisualInstructionContent(
            text: textBuilder(index),
            maneuverType: .turn,
            maneuverModifier: .left,
            roundaboutExitDegrees: nil,
            laneInfo: nil,
            exitNumbers: []
        )
    }
}

struct VisualInstructionFactory: TestFixtureFactory {
    var primaryContentBuilder: (Int) -> VisualInstructionContent = { index in
        VisualInstructionContentFactory().build(index)
    }

    var secondaryContentBuilder: (Int) -> VisualInstructionContent? = { _ in nil }

    func secondaryContent(_ builder: @escaping (Int) -> VisualInstructionContent) -> Self {
        var copy = self
        copy.secondaryContentBuilder = builder
        return copy
    }

    func build(_ index: Int = 0) -> VisualInstruction {
        VisualInstruction(
            primaryContent: primaryContentBuilder(index),
            secondaryContent: secondaryContentBuilder(index),
            subContent: nil,
            triggerDistanceBeforeManeuver: 42.0
        )
    }
}

struct RouteStepFactory: TestFixtureFactory {
    var visualInstructionBuilder: (Int) -> VisualInstruction = { index in
        VisualInstructionFactory().build(index)
    }

    var roadNameBuilder: (Int) -> String = { index in RoadNameFactory().build(index) }

    func build(_ index: Int = 0) -> RouteStep {
        RouteStep(
            geometry: [],
            distance: 100,
            duration: 99,
            roadName: roadNameBuilder(index),
            exits: [],
            instruction: "Walk west on \(roadNameBuilder(index))",
            visualInstructions: [visualInstructionBuilder(index)],
            spokenInstructions: [],
            annotations: nil,
            incidents: [],
            drivingSide: .left,
            roundaboutExitNumber: nil
        )
    }
}

struct RoadNameFactory: TestFixtureFactory { var baseNameBuilder: (Int) -> String = { _ in "Ave" }

    func baseName(_ builder: @escaping (Int) -> String) -> Self {
        var copy = self
        copy.baseNameBuilder = builder
        return copy
    }

    func build(_ index: Int = 0) -> String {
        let numberFormatter = NumberFormatter()
        numberFormatter.numberStyle = .ordinal
        return "\(numberFormatter.string(from: NSNumber(value: index + 1))!) \(baseNameBuilder(index))"
    }
}
