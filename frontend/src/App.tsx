import { BrowserRouter } from "react-router-dom";
import { Toaster } from "@/components/ui/sonner";
import { AppRouter } from "@/router";
import { Crosshair } from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import { cn } from "@/lib/utils";

function NavItem({ to, label, code }: { to: string; label: string; code: string }) {
  const location = useLocation();
  const isActive = location.pathname.startsWith(to);
  return (
    <Link
      to={to}
      className={cn(
        "group relative flex items-center gap-2 px-3 py-2 text-sm",
        isActive ? "text-primary" : "text-muted-foreground hover:text-foreground",
      )}
    >
      <span className={cn("h-1.5 w-1.5 rounded-full", isActive ? "bg-primary" : "bg-muted-foreground/40 group-hover:bg-foreground/70")} />
      <span className="font-mono tracking-tight">{label}</span>
      <span className="mono-label hidden sm:inline opacity-60">/{code}</span>
      {isActive && (
        <span className="absolute -bottom-px left-3 right-3 h-px bg-primary" />
      )}
    </Link>
  );
}

function AppLayout() {
  return (
    <div className="min-h-screen">
      {/* 顶部细琥珀刻度线, 像仪器边框 */}
      <div className="h-px bg-gradient-to-r from-transparent via-primary/60 to-transparent" />
      <header className="sticky top-0 z-50 border-b border-border bg-background/95">
        <div className="mx-auto flex h-14 max-w-7xl items-center gap-6 px-4 sm:px-6">
          <Link to="/" className="group flex items-center gap-3">
            <span className="relative flex h-9 w-9 items-center justify-center border border-primary/40 bg-primary/5 text-primary">
              <Crosshair className="h-5 w-5" />
              <span className="absolute -right-px -top-px h-1.5 w-1.5 border-r border-t border-primary/60" />
              <span className="absolute -bottom-px -left-px h-1.5 w-1.5 border-b border-l border-primary/60" />
            </span>
            <span className="leading-none">
              <span className="display block text-[17px] font-medium text-foreground">碰撞预警处置台</span>
              <span className="mono-label mt-1 block">CONJ · OPS · CONSOLE</span>
            </span>
          </Link>
          <nav className="flex items-center gap-1">
            <NavItem to="/submit" label="任务提交" code="submit" />
            <NavItem to="/monitor" label="状态监控" code="monitor" />
          </nav>
          <div className="ml-auto hidden items-center gap-2.5 border border-border bg-card px-3 py-1.5 text-xs md:flex">
            <span className="led text-accent" />
            <span className="mono-label text-accent/90">LINK · ONLINE</span>
            <span className="text-muted-foreground/60">·</span>
            <span className="font-mono text-muted-foreground" suppressHydrationWarning>
              {new Date().toISOString().slice(0, 10)}
            </span>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        <AppRouter />
      </main>
    </div>
  );
}

function App() {
  return (
    <BrowserRouter>
      <AppLayout />
      <Toaster position="top-right" />
    </BrowserRouter>
  );
}

export default App;
