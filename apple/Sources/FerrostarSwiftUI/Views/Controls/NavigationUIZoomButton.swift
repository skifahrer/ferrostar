import SwiftUI

public struct NavigationUIZoomButton: View {
    let onZoomIn: () -> Void
    let onZoomOut: () -> Void

    public var body: some View {
        VStack(spacing: 0) {
            Button(
                action: onZoomIn,
                label: {
                    Image(systemName: "plus")
                        .resizable()
                        .scaledToFit()
                        .frame(width: 18, height: 18)
                }
            )
            .padding()

            Divider()
                .frame(width: 52)

            Button(
                action: onZoomOut,
                label: {
                    Image(systemName: "minus")
                        .resizable()
                        .scaledToFit()
                        .frame(width: 18, height: 18)
                }
            )
            .padding()
        }
        .foregroundColor(.primary)
        .background(Color(.systemBackground))
        .clipShape(Capsule())
        .shadow(radius: 8)
    }
}

#Preview {
    VStack {
        NavigationUIZoomButton(
            onZoomIn: {},
            onZoomOut: {}
        )
    }
    .padding()
    .background(Color.green)
}
