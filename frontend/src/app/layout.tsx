import "./globals.css";

export const metadata = { title: "SchemeProof AI", description: "Discover. Verify. Qualify. Empower." };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
