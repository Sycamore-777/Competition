import axios from "axios";
import { toast } from "sonner";

const request = axios.create({
  baseURL: "/api/v1",
  timeout: 30000,
});

export const internalRequest = axios.create({
  baseURL: "/internal",
  timeout: 30000,
});

const attachApiKey = (config: any) => {
  const apiKey = localStorage.getItem("api_key") || "dev-api-key";
  config.headers["X-API-Key"] = apiKey;
  return config;
};

request.interceptors.request.use(attachApiKey);
internalRequest.interceptors.request.use(attachApiKey);

const unwrapResponse = (response: any) => {
  const data = response.data;
  if (data.code !== 200 && data.code !== undefined) {
    toast.error(data.message || "请求失败");
    return Promise.reject(new Error(data.message));
  }
  return data;
};

const handleError = (error: any) => {
  const msg =
    error.response?.data?.detail || error.message || "网络异常";
  toast.error(msg);
  return Promise.reject(error);
};

request.interceptors.response.use(
  unwrapResponse,
  handleError,
);

internalRequest.interceptors.response.use(
  unwrapResponse,
  handleError,
);

export default request;
