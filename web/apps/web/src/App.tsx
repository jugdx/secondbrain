import { BrowserRouter, Route, Routes } from "react-router-dom";
import { ToastProvider } from "@brain/ui";
import { DesignSystemPage } from "./core/design-system/DesignSystemPage";
import { SignInGate } from "./features/auth/components/SignInGate";
import { SessionProvider, useSession } from "./features/auth/model/SessionProvider";
import { Explorer } from "./features/Explorer";
import { BrainProvider } from "./features/graph/model/BrainProvider";

function Gate() {
  const { unlocked } = useSession();
  if (!unlocked) return <SignInGate />;
  return (
    <BrainProvider>
      <Explorer />
    </BrainProvider>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <SessionProvider>
        <BrowserRouter>
          <Routes>
            {/* Design system showcase: public, touches no data */}
            <Route path="/design-system" element={<DesignSystemPage />} />
            <Route path="/*" element={<Gate />} />
          </Routes>
        </BrowserRouter>
      </SessionProvider>
    </ToastProvider>
  );
}
