import { Navigate, useParams } from "react-router-dom";

export const AssessmentRunnerPage = () => {
  const { id } = useParams<{ id: string }>();
  return <Navigate to={id ? `/assessments/${id}` : "/assessments"} replace />;
};
