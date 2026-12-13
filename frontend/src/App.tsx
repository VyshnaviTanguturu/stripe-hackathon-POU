import { Routes, Route, Navigate } from "react-router-dom";
import AppShell from "./components/AppShell";
import CustomersHome from "./pages/CustomersHome";
import CustomerDetail from "./pages/CustomerDetail";
import AgentNowApp from "./pages/AgentNowApp";
import PublicReceipt from "./pages/PublicReceipt";
import ActivityPage from "./pages/ActivityPage";
import DemoPanel from "./pages/DemoPanel";
import SetupPage from "./pages/SetupPage";
import BillingPage from "./pages/BillingPage";
import ScenariosPage from "./pages/ScenariosPage";
import DisputeDetail from "./pages/DisputeDetail";
import UsageTab from "./pages/tabs/UsageTab";
import ReconcileTab from "./pages/tabs/ReconcileTab";
import ReceiptsTab from "./pages/tabs/ReceiptsTab";
import DisputesTab from "./pages/tabs/DisputesTab";

export default function App() {
  return (
    <Routes>
      {/* Dashboard routes wrapped in AppShell */}
      <Route element={<AppShell />}>
        <Route path="/" element={<Navigate to="/m/agentnow" replace />} />
        <Route path="/m/:tenantId" element={<CustomersHome />} />

        {/* Customer detail with nested tabs */}
        <Route path="/m/:tenantId/c/:buyerId" element={<CustomerDetail />}>
          <Route index element={<Navigate to="usage" replace />} />
          <Route path="usage" element={<UsageTab />} />
          <Route path="reconcile" element={<ReconcileTab />} />
          <Route path="receipts" element={<ReceiptsTab />} />
          <Route path="disputes" element={<DisputesTab />} />
        </Route>

        {/* Dispute detail */}
        <Route path="/m/:tenantId/d/:disputeId" element={<DisputeDetail />} />

        {/* Billing */}
        <Route path="/m/:tenantId/billing" element={<BillingPage />} />

        {/* Global pages */}
        <Route path="/activity" element={<ActivityPage />} />
        <Route path="/setup" element={<SetupPage />} />
        <Route path="/demo" element={<DemoPanel />} />
        <Route path="/scenarios" element={<ScenariosPage />} />
      </Route>

      {/* AgentNow app — own branding, no dashboard shell */}
      <Route path="/agentnow" element={<AgentNowApp />} />

      {/* Public receipt page — no auth, own branding */}
      <Route path="/r/:receiptId" element={<PublicReceipt />} />
    </Routes>
  );
}
