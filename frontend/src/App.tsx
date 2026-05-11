import { BrowserRouter } from "react-router-dom";
import { Toaster } from "@/components/ui/sonner";
import { AppRouter } from "@/router";
import { Shield } from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

function NavItem({ to, label }: { to: string; label: string }) {
  const location = useLocation();
  const isActive = location.pathname.startsWith(to);
  return (
    <Link to={to}>
      <Button
        variant="ghost"
        size="sm"
        className={cn(
          "text-sm",
          isActive && "bg-accent text-accent-foreground",
        )}
      >
        {label}
      </Button>
    </Link>
  );
}

function AppLayout() {
  return (
    <div className="min-h-screen bg-background">
      <header className="sticky top-0 z-50 border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/60">
        <div className="container mx-auto flex h-14 items-center px-4">
          <Link to="/" className="flex items-center gap-2 mr-6">
            <Shield className="h-5 w-5 text-primary" />
            <span className="font-bold text-sm">碰撞预警分析系统</span>
          </Link>
          <nav className="flex items-center gap-1">
            <NavItem to="/submit" label="任务提交" />
            <NavItem to="/monitor" label="状态监控" />
          </nav>
        </div>
      </header>
      <main className="container mx-auto py-6 px-4">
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
