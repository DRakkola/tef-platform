/** Student-facing routes also include focused exams and portal-based controls. */
export function isStudentWorkspace(pathname: string, role?: string) {
  return (
    pathname !== "/" &&
    role !== "teacher" &&
    !/^\/(admin|teacher)(\/|$)/.test(pathname)
  );
}
