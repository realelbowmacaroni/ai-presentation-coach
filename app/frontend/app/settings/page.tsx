import HardwareAllocation from "./HardwareAllocation";
import SettingsPanel from "./SettingsPanel";

export default function SettingsPage() {
  return (
    <main className="narrow">
      <p className="eyebrow">Settings</p>
      <h1>Your settings</h1>
      <p className="muted">
        Bring your own key to let an AI model write observations. Without a key the report shows
        measurements only.
      </p>
      <SettingsPanel />
      <HardwareAllocation />
    </main>
  );
}
