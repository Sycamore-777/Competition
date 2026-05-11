import axios from "axios";
import { toast } from "sonner";

const request = axios.create({
  baseURL: "/api/v1",
  timeout: 30000,
});

request.interceptors.request.use((config) => {
  const apiKey = localStorage.getItem("api_key") || "dev-api-key";
  config.headers["X-API-Key"] = apiKey;
  return config;
});

request.interceptors.response.use(
  (response) => {
    const data = response.data;
    if (data.code !== 200 && data.code !== undefined) {
      toast.error(data.message || "请求失败");
      return Promise.reject(new Error(data.message));
    }
    return data;
  },
  (error) => {
    const msg =
      error.response?.data?.detail || error.message || "网络异常";
    toast.error(msg);
    return Promise.reject(error);
  },
);

export default request;
