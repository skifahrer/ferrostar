import TestSupport
import XCTest
@testable import FerrostarCoreFFI
@testable import FerrostarSwiftUI

final class DefaultManeuverInstructionViewTests: XCTestCase {
    func testDefaultManeuverInstructionViewUS() {
        assertView {
            DefaultIconographyManeuverView(
                text: "Merge Left onto Something",
                maneuverType: .merge,
                maneuverModifier: .left,
                distanceFormatter: usaDistanceFormatter,
                distanceToNextManeuver: 1500.0,
                theme: TestingInstructionRowTheme()
            )
            .background(.white)
        }
    }

    func testDefaultManeuverInstructionViewDE() {
        assertView {
            DefaultIconographyManeuverView(
                text: "Links einfädeln",
                maneuverType: .merge,
                maneuverModifier: .left,
                distanceFormatter: germanDistanceFormatter,
                distanceToNextManeuver: 1500.0,
                theme: TestingInstructionRowTheme()
            )
            .background(.white)
        }
    }
}
