import "./growth.css";
import "@fontsource-variable/inter/index.css";
import "./styles.css";
import "./master.css";
import "./knowledge.css";
import "./profile.css";
import "./engine.css";
import "./contacts.css";
import "./drafts.css";
import "./mail.css";
export const metadata = {
  title: "SignalIQ | IMR workspace",
  description: "Introspective Market Research sales workspace",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
import "./partners.css";
import "./sales.css";
