import BackButton from "../../components/nav/BackButton";
import SettingsPanel from "./SettingsPanel";

export default function SettingsPage() {
  return (
    <main>
      <BackButton />
      <h1>Settings</h1>
      <p className="muted">
        Bring your own key to let an AI model write observations. Without a key the app runs in
        Metrics-Only mode.
      </p>
      <SettingsPanel />
    </main>
  );
}
