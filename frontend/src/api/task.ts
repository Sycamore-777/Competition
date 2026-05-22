import type {
  APIResponse,
  TaskCreateResponse,
  TaskDetail,
  TaskResult,
  TaskRetryResponse,
  TaskSummary,
  AgentState,
} from "@/types/task";
import request, { internalRequest } from "./request";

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

  approveManualReview: async (taskId: string): Promise<TaskResult> => {
    const res = await request.post<unknown, APIResponse<TaskResult>>(
      `/tasks/${taskId}/manual-review/approve`,
    );
    return res.data;
  },

  list: async (): Promise<TaskSummary[]> => {
    const res = await request.get<unknown, APIResponse<TaskSummary[]>>("/tasks");
    return res.data;
  },

  getAgentState: async (taskId: string): Promise<AgentState> => {
    const res = await internalRequest.get<unknown, APIResponse<AgentState>>(
      `/tasks/${taskId}/agent-state`,
    );
    return res.data;
  },
};
