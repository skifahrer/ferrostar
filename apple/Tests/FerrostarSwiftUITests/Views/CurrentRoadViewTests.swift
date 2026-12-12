import SwiftUI
import XCTest
@testable import FerrostarSwiftUI

struct CustomRoadNameViewTheme: RoadNameViewTheme {
    let textColor: Color = .white
    let textFont: Font = .headline
    let backgroundColor: Color = .green
    let borderColor: Color = .yellow
}

final class CurrentRoadViewTests: XCTestCase {
    func testDefaultCurrentRoadView() {
        assertView {
            CurrentRoadNameView(currentRoadName: "Sesame Street")
        }
    }

    func testDefaultCurrentRoadViewFunkyStyle() {
        assertView {
            CurrentRoadNameView(currentRoadName: "Sesame Street")
                .theme(CustomRoadNameViewTheme())
                .borderWidth(6)
                .padding(EdgeInsets(top: 16, leading: 16, bottom: 16, trailing: 16))
                .shape(RoundedRectangle(cornerRadius: 16))
        }
    }

    func testDefaultCurrentRoadViewNil() {
        assertView {
            CurrentRoadNameView(currentRoadName: nil)
        }
    }

    func testDefaultCurrentRoadViewBlank() {
        assertView {
            CurrentRoadNameView(currentRoadName: "")
        }
    }

    /// 44 AnyShape needs iOS 16, so the road name's shape is erased by hand: it draws what it wraps.
    func testErasedShapeDrawsTheShapeItWraps() {
        let rects = [CGRect.zero, CGRect(x: 0, y: 0, width: 1, height: 1), CGRect(x: -5, y: 3, width: 320, height: 48)]
        for rect in rects {
            XCTAssertEqual(ErasedShape(RoundedRectangle(cornerRadius: 48)).path(in: rect),
                           RoundedRectangle(cornerRadius: 48).path(in: rect))
            XCTAssertEqual(ErasedShape(Capsule()).path(in: rect), Capsule().path(in: rect))
            XCTAssertEqual(ErasedShape(ErasedShape(Circle())).path(in: rect), Circle().path(in: rect))
        }
    }
}
