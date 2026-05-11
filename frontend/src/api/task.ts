import type {
  APIResponse,
  TaskCreateResponse,
  TaskDetail,
  TaskResult,
  TaskRetryResponse,
  TaskSummary,
} from "@/types/task";
import request from "./request";

export const taskApi = {
  create: async (formData: FormData): Promise<TaskCreateResponse> => {
    const res = await request.post<unknown, APIResponse<TaskCreateResponse>>(
      "/tasks",
      formData,
      { headers: { "Content-Type": "multipart/form-data" } },
    );
    return res.data;
  },

  getStatus: async (taskId: string): Promise<TaskDetail> => {
    const res = await request.get<unknown, APIResponse<TaskDetail>>(
      `/tasks/${taskId}`,
    );
    return res.data;
  },

  getResult: async (taskId: string): Promise<TaskResult> => {
    const res = await request.get<unknown, APIResponse<TaskResult>>(
      `/tasks/${taskId}/result`,
    );
    return res.data;
  },

  retry: async (taskId: string): Promise<TaskRetryResponse> => {
    const res = await request.post<unknown, APIResponse<TaskRetryResponse>>(
      `/tasks/${taskId}/retry`,
    );
    return res.data;
  },

  list: async (): Promise<TaskSummary[]> => {
    const res = await request.get<unknown, APIResponse<TaskSummary[]>>("/tasks");
    return res.data;
  },
};
