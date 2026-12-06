import { useCallback } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  getSubscription,
  cancelSubscription,
  resumeSubscription,
  getCredits,
  getUsage,
  getOrders,
  getInvoices,
  getProducts,
} from "../api";

export const BILLING_SUBSCRIPTION_KEY = ["billing", "subscription"];

export function useBillingData(section: string) {
  const queryClient = useQueryClient();

  const subscription = useQuery({
    queryKey: BILLING_SUBSCRIPTION_KEY,
    queryFn: getSubscription,
    staleTime: 30_000,
  });
  const credits = useQuery({
    queryKey: ["billing", "credits"],
    queryFn: getCredits,
    enabled: section === "credits",
  });
  const usage = useQuery({
    queryKey: ["billing", "usage"],
    queryFn: getUsage,
    enabled: section === "credits",
  });
  const orders = useQuery({
    queryKey: ["billing", "orders"],
    queryFn: getOrders,
    enabled: section === "payments",
  });
  const invoices = useQuery({
    queryKey: ["billing", "invoices"],
    queryFn: getInvoices,
    enabled: section === "payments",
  });
  const products = useQuery({
    queryKey: ["billing", "products"],
    queryFn: getProducts,
    enabled: section === "credits",
    staleTime: 5 * 60_000,
  });

  const invalidateAll = useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: ["billing"] });
    void queryClient.invalidateQueries({ queryKey: ["learning"] });
  }, [queryClient]);

  const cancelMutation = useMutation({
    mutationFn: cancelSubscription,
    onSuccess: (data) => {
      queryClient.setQueryData(BILLING_SUBSCRIPTION_KEY, data);
      invalidateAll();
    },
  });
  const resumeMutation = useMutation({
    mutationFn: resumeSubscription,
    onSuccess: (data) => {
      queryClient.setQueryData(BILLING_SUBSCRIPTION_KEY, data);
      invalidateAll();
    },
  });

  return {
    subscription,
    credits,
    usage,
    orders,
    invoices,
    products,
    cancelMutation,
    resumeMutation,
    invalidateAll,
  };
}
