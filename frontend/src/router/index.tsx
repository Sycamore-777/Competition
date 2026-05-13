import { Routes, Route, Navigate } from "react-router-dom";
import { Chat } from "@/pages/Chat";
import { TaskMonitor } from "@/pages/TaskMonitor";
import { TaskResult } from "@/pages/TaskResult";

export function AppRouter() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/submit" replace />} />
      <Route path="/submit" element={<Chat />} />
      <Route path="/monitor" element={<TaskMonitor />} />
      <Route path="/monitor/:taskId" element={<TaskMonitor />} />
      <Route path="/result/:taskId" element={<TaskResult />} />
    </Routes>
  );
}
