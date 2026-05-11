import { create } from "zustand";
import type { TaskDetail, TaskResult, TaskSummary } from "@/types/task";
import { taskApi } from "@/api/task";

interface TaskStore {
  currentTask: TaskDetail | null;
  taskResult: TaskResult | null;
  taskHistory: TaskSummary[];

  submitTask: (formData: FormData) => Promise<string>;
  fetchTaskStatus: (taskId: string) => Promise<void>;
  fetchTaskResult: (taskId: string) => Promise<void>;
  retryTask: (taskId: string) => Promise<void>;
  loadHistory: () => Promise<void>;
  clearCurrentTask: () => void;
}

export const useTaskStore = create<TaskStore>((set) => ({
  currentTask: null,
  taskResult: null,
  taskHistory: [],

  submitTask: async (formData: FormData) => {
    const res = await taskApi.create(formData);
    const taskSummary: TaskDetail = {
      task_id: res.task_id,
      task_type: formData.get("task_type") as TaskDetail["task_type"],
      status: res.status,
      current_step: null,
      step_statuses: {
        document_parsing: { status: "wait", started_at: null, finished_at: null, duration: null, error: null },
        field_extraction: { status: "wait", started_at: null, finished_at: null, duration: null, error: null },
        action_advisory: { status: "wait", started_at: null, finished_at: null, duration: null, error: null },
        result_generation: { status: "wait", started_at: null, finished_at: null, duration: null, error: null },
      },
      input_files: [],
      input_url: null,
      strategy_config: null,
      retry_count: 0,
      error_message: null,
      created_at: res.created_at,
      updated_at: res.created_at,
    };
    set({ currentTask: taskSummary, taskResult: null });
    return res.task_id;
  },

  fetchTaskStatus: async (taskId: string) => {
    const task = await taskApi.getStatus(taskId);
    set({ currentTask: task });
  },

  fetchTaskResult: async (taskId: string) => {
    const result = await taskApi.getResult(taskId);
    set({ taskResult: result });
  },

  retryTask: async (taskId: string) => {
    await taskApi.retry(taskId);
    const task = await taskApi.getStatus(taskId);
    set({ currentTask: task, taskResult: null });
  },

  loadHistory: async () => {
    const history = await taskApi.list();
    set({ taskHistory: history });
  },

  clearCurrentTask: () => set({ currentTask: null, taskResult: null }),
}));
