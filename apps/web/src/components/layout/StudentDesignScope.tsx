import { useLayoutEffect } from "react";
import { useLocation } from "react-router-dom";
import { useAuth } from "@/features/auth";
import { isStudentWorkspace } from "./studentDesign";
import "./student-design.css";

/** Root scope lets Radix portals and focused activities share the workspace theme. */
export function StudentDesignScope() {
  const { pathname } = useLocation();
  const { user } = useAuth();
  const enabled = isStudentWorkspace(pathname, user?.role);
  useLayoutEffect(() => {
    document.documentElement.toggleAttribute("data-student-design", enabled);
    return () =>
      document.documentElement.removeAttribute("data-student-design");
  }, [enabled]);
  return null;
}
