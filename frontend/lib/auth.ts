import { ApiError, api } from "@/lib/api";

export async function requireUser() {
  try {
    return await api.currentUser();
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      return null;
    }
    throw error;
  }
}