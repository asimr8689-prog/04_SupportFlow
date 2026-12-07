// Minimal stand-in used ONLY when @types/react is not installed (tsconfig.offline.json).
// It checks application logic and data types. It does NOT validate JSX element props
// or React's real signatures. Run `npm run typecheck` with the real types for that.
declare module "react" {
  export type ReactNode = any;
  export interface Context<T> { Provider: (props: { value: T; children?: ReactNode }) => any }
  export function createContext<T>(value: T): Context<T>;
  export function useContext<T>(context: Context<T>): T;
  export function useState<T>(initial: T | (() => T)): [T, (next: T | ((previous: T) => T)) => void];
  export function useEffect(effect: () => void | (() => void), deps?: unknown[]): void;
  export function useMemo<T>(factory: () => T, deps: unknown[]): T;
  export function useCallback<T extends (...args: never[]) => unknown>(callback: T, deps: unknown[]): T;
  export function useRef<T>(initial: T): { current: T };
  export function useId(): string;
}
declare module "react/jsx-runtime" {
  export namespace JSX {
    type Element = any;
    interface ElementProps {
      onChange?: (event: any) => void;
      onClick?: (event: any) => void;
      onSubmit?: (event: any) => void;
      [name: string]: any;
    }
    interface IntrinsicElements { [tag: string]: ElementProps }
    interface IntrinsicAttributes { key?: string | number }
    interface ElementChildrenAttribute { children: object }
  }
  export const jsx: any;
  export const jsxs: any;
  export const Fragment: any;
}
declare module "react-dom/client" {
  export function createRoot(element: Element): { render(node: unknown): void };
}
