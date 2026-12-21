import { createRoot } from "react-dom/client";
import { ThemeProvider } from "next-themes";

import "./index.css";

const screen = import.meta.env.MODE === "laura" ? import("./pages/Laura") : import("./App");
screen.then(({default: App}) => {
createRoot(document.getElementById("root")!).render(
  <ThemeProvider attribute="class" defaultTheme="light" enableSystem={false} storageKey="laca-financeiro-tema">
    <App />
  </ThemeProvider>,
);
});
