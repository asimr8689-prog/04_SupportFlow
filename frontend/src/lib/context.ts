import { createContext, useContext } from "react";
import type { Api } from "../api/endpoints";
import type { Agent, Meta } from "../api/types";

export interface AppContextValue { api: Api; agent: Agent; meta: Meta }
export const AppContext = createContext<AppContextValue | null>(null);
export function useApp(): AppContextValue {
  const value = useContext(AppContext);
  if (!value) throw new Error("AppContext is missing.");
  return value;
}
