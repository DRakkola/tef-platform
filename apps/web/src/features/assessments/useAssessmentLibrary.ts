import { useEffect } from "react";
import { useQuery, keepPreviousData } from "@tanstack/react-query";
import { telemetry } from "@/features/analytics/telemetry";
import {
  fetchCatalog,
  fetchActiveAttempt,
  fetchHistory,
  fetchRecommendation,
} from "./studentApi";
import type { AssessmentFiltersState } from "./types";
export { AuthRequiredError } from "./studentApi";

export function useAssessmentLibrary(
  filters?: AssessmentFiltersState,
  page = 1,
  historyPage = 1,
) {
  const params = new URLSearchParams({
    page: String(page),
    page_size: "12",
    diagnostic: "false",
  });
  if (filters?.type && filters.type !== "all")
    params.set("assessment_type", filters.type);
  if (filters?.level && filters.level !== "all")
    params.set("level", filters.level);
  if (filters?.duration && filters.duration !== "all")
    params.set("duration", filters.duration);
  if (filters?.search.trim())
    params.set("search", filters.search.trim().slice(0, 200));
  const query = params.toString();
  const assessmentsQuery = useQuery({
    queryKey: ["assessments", "list", query],
    queryFn: () => fetchCatalog(query),
    placeholderData: keepPreviousData,
    staleTime: 60000,
  });
  const activeAttemptQuery = useQuery({
    queryKey: ["assessments", "active-attempt"],
    queryFn: fetchActiveAttempt,
    staleTime: 10000,
    refetchInterval: 15000,
  });
  const recommendationQuery = useQuery({
    queryKey: ["assessments", "recommendation"],
    queryFn: fetchRecommendation,
    staleTime: 60000,
  });
  const historyQuery = useQuery({
    queryKey: ["assessments", "history", historyPage],
    queryFn: () => fetchHistory(`limit=10&offset=${(historyPage - 1) * 10}`),
    staleTime: 30000,
  });
  useEffect(() => {
    telemetry.track("assessment_library_viewed", {});
  }, []);
  return {
    assessments: assessmentsQuery.data?.items ?? [],
    total: assessmentsQuery.data?.total ?? 0,
    recommendation: recommendationQuery.data,
    activeAttempt: activeAttemptQuery.data,
    history: historyQuery.data ?? [],
    isLoading: assessmentsQuery.isLoading,
    isRefreshing: assessmentsQuery.isFetching,
    isHistoryLoading: historyQuery.isLoading,
    isRecommendationLoading: recommendationQuery.isLoading,
    isError: assessmentsQuery.isError,
    historyError: historyQuery.error,
    activeAttemptError: activeAttemptQuery.error,
    error:
      assessmentsQuery.error ||
      activeAttemptQuery.error ||
      historyQuery.error ||
      recommendationQuery.error,
    refetch: () => {
      void assessmentsQuery.refetch();
      void activeAttemptQuery.refetch();
      void recommendationQuery.refetch();
      void historyQuery.refetch();
    },
    refetchActiveAttempt: () => activeAttemptQuery.refetch(),
  };
}
