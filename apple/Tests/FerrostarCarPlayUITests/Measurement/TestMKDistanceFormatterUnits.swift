import MapKit
import Testing
@testable import FerrostarCarPlayUI

struct TestMKDistanceFormatterUnits {
    @Test("test metric units", arguments: [
        Locale(identifier: "fr_FR"),
        Locale(identifier: "de_DE"),
        Locale(identifier: "ja_JP"),
    ])
    func metricUnits(locale: Locale) {
        let (shortUnit, longUnit) = MKDistanceFormatter.Units.metric.getShortAndLong(
            for: locale
        )
        #expect(shortUnit == .meters)
        #expect(longUnit == .kilometers)
    }

    @Test("Test imperial units", arguments: [
        Locale(identifier: "en_US"),
        Locale(identifier: "en_CA"),
    ])
    func imperialUnits(locale: Locale) {
        let (shortUnit, longUnit) = MKDistanceFormatter.Units.imperial.getShortAndLong(
            for: locale
        )
        #expect(shortUnit == .feet)
        #expect(longUnit == .miles)
    }

    @Test("Test imperial UK", arguments: [
        Locale(identifier: "en_GB"),
    ])
    func testImperialWithYards(locale: Locale) {
        let (shortUnit, longUnit) = MKDistanceFormatter.Units.imperialWithYards.getShortAndLong(
            for: locale
        )
        #expect(shortUnit == .yards)
        #expect(longUnit == .miles)
    }

    // MARK: Test Thresholds

    @Test("test metric threshold", arguments: [
        Locale(identifier: "fr_FR"),
        Locale(identifier: "de_DE"),
        Locale(identifier: "ja_JP"),
    ])
    func metricThreshold(locale: Locale) {
        #expect(MKDistanceFormatter.Units.metric.thresholdForLargeUnit(for: locale) == 1000)
    }

    @Test("Test imperial threshold", arguments: [
        Locale(identifier: "en_US"),
        Locale(identifier: "en_CA"),
    ])
    func imperialUnitsThreshold(locale: Locale) {
        #expect(MKDistanceFormatter.Units.imperial.thresholdForLargeUnit(for: locale) == 289)
    }

    @Test("Test imperial UK threshold", arguments: [
        Locale(identifier: "en_GB"),
    ])
    func imperialUKThreshold(locale _: Locale) {
        #expect(
            MKDistanceFormatter.Units.imperialWithYards.thresholdForLargeUnit(for: .current) == 300
        )
    }

    // MARK: The locale's own units

    /// 44 `.default` reads the locale's measurement system without iOS 16's `measurementSystem`.
    @Test("default units follow the locale", arguments: [
        ("en_US", .feet, .miles, 289),
        ("en_GB", .yards, .miles, 300),
        ("en_CA", .meters, .kilometers, 1000),
        ("de_DE", .meters, .kilometers, 1000),
        ("fr_FR", .meters, .kilometers, 1000),
        ("ja_JP", .meters, .kilometers, 1000),
        ("sk_SK", .meters, .kilometers, 1000),
    ] as [(String, UnitLength, UnitLength, Double)])
    func defaultUnits(identifier: String, short: UnitLength, long: UnitLength, threshold: Double) {
        let locale = Locale(identifier: identifier)
        let (shortUnit, longUnit) = MKDistanceFormatter.Units.default.getShortAndLong(for: locale)
        #expect(shortUnit == short)
        #expect(longUnit == long)
        #expect(MKDistanceFormatter.Units.default.thresholdForLargeUnit(for: locale) == threshold)
    }
}
