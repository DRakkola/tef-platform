/** Student-facing routes also include focused exams and portal-based controls. */
export function isStudentWorkspace(pathname: string, role?: string) {
  return (
    pathname !== "/" &&
    role !== "teacher" &&
    !/^\/(login|register)\/?$/i.test(pathname) &&
    !/^\/(admin|teacher)(\/|$)/.test(pathname)
  );
}
