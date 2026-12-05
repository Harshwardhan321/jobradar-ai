import { useEffect, useState } from "react";
import { fetchHealth } from "./api/client";
import { DashboardLayout } from "./components/layout/DashboardLayout";
import { AllJobsPage } from "./pages/AllJobsPage";
import { ApplicationsPage } from "./pages/ApplicationsPage";
import { OverviewPage } from "./pages/OverviewPage";
import { ProfilePage } from "./pages/ProfilePage";
import { RecommendedJobsPage } from "./pages/RecommendedJobsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { HealthStatus, NavSection } from "./types";

const sectionTitles: Record<NavSection, string> = {
  overview: "Overview",
  recommended: "Recommended Jobs",
  "all-jobs": "All Jobs",
  applications: "My Applications",
  profile: "My Profile",
  settings: "Settings",
};

export function App() {
  const [activeSection, setActiveSection] = useState<NavSection>("overview");
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthError, setHealthError] = useState(false);

  useEffect(() => {
    fetchHealth()
      .then((data) => {
        setHealth(data);
        setHealthError(false);
      })
      .catch(() => {
        setHealthError(true);
      });
  }, []);

  const renderPage = () => {
    switch (activeSection) {
      case "overview":
        return <OverviewPage />;
      case "recommended":
        return <RecommendedJobsPage />;
      case "all-jobs":
        return <AllJobsPage />;
      case "applications":
        return <ApplicationsPage />;
      case "profile":
        return <ProfilePage />;
      case "settings":
        return <SettingsPage />;
    }
  };

  return (
    <DashboardLayout
      activeSection={activeSection}
      onSelectSection={setActiveSection}
      title={sectionTitles[activeSection]}
      health={health}
      healthError={healthError}
    >
      {renderPage()}
    </DashboardLayout>
  );
}

export default App;
