import {Studio} from "@/features/admin/oral/Studio"
/**
 * Application route configurations.
 */

import React, { useEffect } from "react";
import { StudentDesignScope } from "@/components/layout/StudentDesignScope";
import { apiClient } from "@/core/api";
import { PracticeCorrectionPage } from "@/features/learning/PracticeCorrectionPage";
import { LearningPricingPage } from "@/features/learning/PricingPage";
import { ScoreSimulator } from "@/features/learning/ScoreSimulator";
import { SpeakingLaunchPage } from "@/features/learning/SpeakingLaunchPage";
import { TodayPage } from "@/features/learning/TodayPage";
import { FullSimulationPage } from "@/features/learning/SimulationPages";
import { PracticeHubPage as LearningPracticeHubPage, StartPracticePage, PracticeSessionPage as LearningPracticeSessionPage } from "@/features/learning/PracticePages";
import { ReviewPage } from "@/features/learning/ReviewPage";
import { LearningProgressPage } from "@/features/learning/ProgressPage";
import { LearningOnboardingPage } from "@/features/learning/OnboardingPage";
import { ReferralPage } from "@/features/learning/ReferralPage";
import {
  BrowserRouter,
  Routes,
  Route,
  Navigate,
  useLocation,
} from "react-router-dom";
import { HomePage } from "./HomePage";
import { LoginPage, ProtectedRoute } from "@/features/auth";
import { GOOGLE_CALLBACK_PATH } from "@/features/auth/authNavigation";
import { GoogleCallbackPage } from "@/features/auth/GoogleCallbackPage";
import { NotFoundPage } from "@/components/NotFoundPage";



import { LearningRecommendationsPage } from "@/features/learning/RecommendationsPage";

import {
  AssessmentsListPage as StudentAssessmentsPage,
  AssessmentDetailPage,
  AssessmentTakingPage,
  AssessmentResultsPage,
  AssessmentRunnerPage,
  DiagnosticReadingPage,
  DiagnosticLandingPage,
  DiagnosticResultsPage,
} from "@/features/assessments";
import {
  ExercisePracticePage,
  ExercisesCatalogPage,
} from "@/features/exercises";
import { TeachersDirectoryPage, TeacherDetailPage } from "@/features/teachers";
import {
  TeacherDashboardPage,
  TeacherAvailabilityPage,
} from "@/features/teacher-dashboard";
import { TeacherBookingsPage } from "@/features/teacher-bookings";
import {
  TeacherCorrectionsPage,
  TeacherCorrectionWorkspacePage,
} from "@/features/teacher-corrections";
import { BookingPage, MyBookingsPage } from "@/features/bookings";
import {
  WritingEditorPage,
  WritingSubmissionsPage,
  WritingResultPage,
} from "@/features/writing";
import { SpeakingSessionPage } from "@/features/speaking";
import {
  AdminDashboardPage,
  AdminDiagnosticPage,
  SkillsManagerPage,
  AssessmentsListPage as AdminAssessmentsPage,
  AssessmentEditorPage,
  QuestionsListPage,
  QuestionGroupsPage,
  SharedDocumentsPage,
  QuestionGroupEditorPage,
  QuestionWorkspacePage,
  AIGenerationPage,
  ExercisesListPage,
  ExerciseEditorPage,
  ExerciseDetailPage,
  ExerciseImportStudioPage,
  ExerciseImportJobDetailPage,
  WritingTasksListPage,
  MediaManagerPage,
  ReviewsManagerPage,
  AuditLogsPage,
} from "@/features/admin";
import {
  PracticeHubPage,
  PracticeQueuePage,
  PracticeRequestPage,
  PracticeSessionPage,
  PracticeResultPage,
} from "@/features/practice-pool";
import {
  CheckoutPage,
  BillingHubPage,
  TeacherEarningsPage,
  AdminBillingPage,
} from "@/features/billing";

import { AdminAnalyticsPage } from "@/features/admin/analytics/AdminAnalyticsPage";
import { AIJobsPage } from "@/features/admin/ai-jobs/AIJobsPage";
import { AdminHealthPage } from "@/features/admin/health/AdminHealthPage";
import { AdminExperimentsPage } from "@/features/admin/experiments/AdminExperimentsPage";
import { AdminSupportPage } from "@/features/admin/support/AdminSupportPage";
import { AdminBetaControlPage } from "@/features/admin/beta/AdminBetaControlPage";
import {
  OverviewPage as AIStudioOverviewPage,
  AssessmentWritingPage,
  AssessmentSpeakingPage,
  ExaminerStudioPage,
  PromptLabPage,
  RunsPage as AIStudioRunsPage,
  TemplatesPage as AIStudioTemplatesPage,
  AIStudioAdminPage,
} from "@/features/admin/ai-studio";
import { ScenariosPage } from "@/features/admin/ai-studio/scenarios/ScenariosPage";
import { MicroFeedbackWidget } from "@/features/feedback/MicroFeedbackWidget";

import { NotificationsPage } from "@/features/notifications";
import { SettingsPage } from "@/features/settings";
import { HelpPage, ArticleDetailPage } from "@/features/help";
import { DesignSystemPage } from "@/features/admin/design-system/DesignSystemPage";
import {
  OfflineBanner,
  SessionExpiredDialog,
  ForbiddenPage,
  MaintenancePage,
} from "@/components/feedback";

function ReferralAttribution() {
  const { search } = useLocation();
  const code = new URLSearchParams(search).get("ref");
  useEffect(() => { if (code && /^[A-Za-z0-9_-]{8,40}$/.test(code)) void apiClient("/referrals/capture", { method: "POST", credentials: "include", body: JSON.stringify({ code }) }).catch(() => undefined); }, [code]);
  return null;
}

function RouteFeedbackWidget() {
  const { pathname } = useLocation();
  if (
    [
      "/", "/login", "/register", GOOGLE_CALLBACK_PATH, "/diagnostic", "/admin/diagnostic",
    ].includes(pathname) ||
    /^\/(billing|referrals|progress|readiness)\/?$/.test(pathname) ||
    /^\/dashboard\/?$/i.test(pathname) ||
    pathname.startsWith("/practice/sessions/") ||
    /^\/(pricing|speaking)\/?$/.test(pathname) ||
    /^\/speaking\/(sessions\/)?[^/]+\/?$/.test(pathname) ||
    pathname.startsWith("/diagnostic/") ||
    pathname.startsWith("/admin/assessments") ||
    pathname.startsWith("/admin/speaking") ||
    /^\/admin\/questions\/?$/.test(pathname) ||
    pathname.startsWith("/assessments") ||
    /^\/attempts\/[^/]+$/.test(pathname)
  )
    return null;
  return <MicroFeedbackWidget />;
}

export const AppRoutes: React.FC = () => {
  return (
    <BrowserRouter>
      <StudentDesignScope />
      <OfflineBanner />
      <SessionExpiredDialog />
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<LoginPage initialTab="register" />} />
        <Route path={GOOGLE_CALLBACK_PATH} element={<GoogleCallbackPage />} />
        <Route path="/onboarding" element={<ProtectedRoute><LearningOnboardingPage /></ProtectedRoute>} />
        <Route path="/dashboard" element={<ProtectedRoute><TodayPage /></ProtectedRoute>} />
        <Route path="/simulations/full" element={<ProtectedRoute><FullSimulationPage /></ProtectedRoute>} />
        <Route path="/simulations/full/:id" element={<ProtectedRoute><FullSimulationPage /></ProtectedRoute>} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/help" element={<HelpPage />} />
        <Route path="/help/:slug" element={<ArticleDetailPage />} />
        <Route path="/notifications" element={<NotificationsPage />} />
        <Route path="/readiness" element={<ProtectedRoute><LearningProgressPage /></ProtectedRoute>} />
        <Route path="/progress" element={<ProtectedRoute><LearningProgressPage /></ProtectedRoute>} />
        <Route path="/recommendations" element={<ProtectedRoute><LearningRecommendationsPage /></ProtectedRoute>} />
        <Route
          path="/assessments"
          element={
            <ProtectedRoute>
              <StudentAssessmentsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/assessments/:id"
          element={
            <ProtectedRoute>
              <AssessmentDetailPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/assessments/:id/runner"
          element={
            <ProtectedRoute>
              <AssessmentRunnerPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/attempts/:id"
          element={
            <ProtectedRoute>
              <AssessmentTakingPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/attempts/:id/results"
          element={
            <ProtectedRoute>
              <AssessmentResultsPage />
            </ProtectedRoute>
          }
        />
        <Route path="/exercises" element={<ExercisesCatalogPage />} />
        <Route path="/exercises/:id" element={<ExercisePracticePage />} />

        <Route path="/practice/attempts/:id" element={<ProtectedRoute><PracticeCorrectionPage /></ProtectedRoute>} />
        <Route path="/practice/start" element={<ProtectedRoute><StartPracticePage /></ProtectedRoute>} />
        <Route path="/practice/sessions/:id" element={<ProtectedRoute><LearningPracticeSessionPage /></ProtectedRoute>} />
        <Route path="/practice/reviews" element={<ProtectedRoute><ReviewPage /></ProtectedRoute>} />
        <Route path="/referrals" element={<ProtectedRoute><ReferralPage /></ProtectedRoute>} />
        {/* Public Adaptive Diagnostic (guest) */}
        <Route path="/diagnostic" element={<DiagnosticLandingPage />} />
        <Route
          path="/diagnostic/:attemptId"
          element={<DiagnosticReadingPage />}
        />
        <Route
          path="/diagnostic/:id/results"
          element={<DiagnosticResultsPage />}
        />

        {/* Practice Experience */}
        <Route path="/practice" element={<ProtectedRoute><LearningPracticeHubPage /></ProtectedRoute>} />

        {/* Teachers Directory & Booking */}
        <Route path="/teachers" element={<TeachersDirectoryPage />} />
        <Route path="/teachers/:id" element={<TeacherDetailPage />} />
        <Route path="/teachers/:teacherId/book" element={<BookingPage />} />
        <Route path="/teachers/:id/book" element={<BookingPage />} />
        <Route path="/booking/:teacherId" element={<BookingPage />} />
        <Route path="/booking" element={<Navigate to="/teachers" replace />} />
        <Route
          path="/bookings/new"
          element={<Navigate to="/teachers" replace />}
        />
        <Route path="/bookings" element={<MyBookingsPage />} />
        <Route path="/my-bookings" element={<MyBookingsPage />} />

        {/* Writing Workshop & Submissions */}
        <Route path="/writing" element={<WritingSubmissionsPage />} />
        <Route path="/writing/tasks/:id" element={<WritingEditorPage />} />
        <Route path="/writing/:id/result" element={<WritingResultPage />} />
        <Route
          path="/writing/attempts/:id/result"
          element={<WritingResultPage />}
        />

        {/* Speaking Lab */}
        <Route path="/speaking" element={<ProtectedRoute><SpeakingLaunchPage /></ProtectedRoute>} />
        <Route
          path="/speaking/sessions/:sessionId"
          element={<SpeakingSessionPage />}
        />
        <Route path="/speaking/:id" element={<SpeakingSessionPage />} />

        {/* Practice Pool Routes */}
        <Route path="/practice-pool" element={<PracticeHubPage />} />
        <Route path="/practice-pool/queue" element={<PracticeQueuePage />} />
        <Route
          path="/practice-pool/request/:id"
          element={<PracticeRequestPage />}
        />
        <Route
          path="/practice-pool/session/:id"
          element={<PracticeSessionPage />}
        />
        <Route
          path="/practice-pool/session/:id/result"
          element={<PracticeResultPage />}
        />
        {/* Backward-compat aliases for practice pool paths */}
        <Route
          path="/practice/queue"
          element={<Navigate to="/practice-pool/queue" replace />}
        />
        <Route path="/practice/request/:id" element={<PracticeRequestPage />} />
        <Route path="/practice/session/:id" element={<PracticeSessionPage />} />
        <Route
          path="/practice/session/:id/result"
          element={<PracticeResultPage />}
        />

        {/* Billing & Monetization Routes */}
        <Route path="/pricing" element={<LearningPricingPage />} />
        <Route path="/pricing/score-simulator" element={<ProtectedRoute><ScoreSimulator /></ProtectedRoute>} />
        <Route path="/checkout" element={<CheckoutPage />} />
        <Route path="/billing" element={<ProtectedRoute requiredRole="student"><BillingHubPage /></ProtectedRoute>} />
        <Route
          path="/billing/subscription"
          element={<Navigate to="/billing" replace />}
        />
        <Route path="/billing/orders" element={<Navigate to="/billing?section=payments" replace />} />
        <Route path="/billing/usage" element={<Navigate to="/billing?section=credits" replace />} />
        {/* Teacher Portal Routes */}
        <Route path="/teacher" element={<TeacherDashboardPage />} />
        <Route
          path="/teacher/dashboard"
          element={<Navigate to="/teacher" replace />}
        />
        <Route path="/teacher/bookings" element={<TeacherBookingsPage />} />
        <Route
          path="/teacher/availability"
          element={<TeacherAvailabilityPage />}
        />
        <Route path="/teacher/earnings" element={<TeacherEarningsPage />} />
        <Route
          path="/teacher/corrections"
          element={<TeacherCorrectionsPage />}
        />
        <Route
          path="/teacher/corrections/:id"
          element={<TeacherCorrectionWorkspacePage />}
        />

        {/* Content Studio Admin Routes */}
        <Route path="/admin" element={<AdminDashboardPage />} />
        <Route path="/admin/beta" element={<AdminBetaControlPage />} />
        <Route path="/admin/ai-jobs" element={<ProtectedRoute requiredRole="admin"><AIJobsPage /></ProtectedRoute>} />
        <Route
          path="/admin/ai-sandbox"
          element={<Navigate to="/admin/ai-studio" replace />}
        />

        {/* TEF AI Studio Routes */}
        <Route path="/admin/ai-studio" element={<AIStudioOverviewPage />} />
        <Route
          path="/admin/ai-studio/assessment/writing"
          element={<AssessmentWritingPage />}
        />
        <Route
          path="/admin/ai-studio/assessment/speaking"
          element={<AssessmentSpeakingPage />}
        />
        <Route
          path="/admin/ai-studio/examiner"
          element={<ExaminerStudioPage />}
        />
        <Route path="/admin/ai-studio/scenarios" element={<ScenariosPage />} />
        <Route path="/admin/ai-studio/prompt-lab" element={<PromptLabPage />} />
        <Route path="/admin/ai-studio/runs" element={<AIStudioRunsPage />} />
        <Route
          path="/admin/ai-studio/templates"
          element={<AIStudioTemplatesPage />}
        />
        <Route
          path="/admin/ai-studio/administration"
          element={<AIStudioAdminPage />}
        />
        <Route path="/admin/analytics" element={<AdminAnalyticsPage />} />
        <Route path="/admin/health" element={<AdminHealthPage />} />
        <Route path="/admin/experiments" element={<AdminExperimentsPage />} />
        <Route path="/admin/support" element={<AdminSupportPage />} />
        <Route path="/admin/billing" element={<AdminBillingPage />} />
        <Route path="/admin/skills" element={<SkillsManagerPage />} />
        <Route
          path="/admin/assessments"
          element={
            <ProtectedRoute requiredRole="admin">
              <AdminAssessmentsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/admin/diagnostic"
          element={
            <ProtectedRoute requiredRole="admin">
              <AdminDiagnosticPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/admin/assessments/:id"
          element={
            <ProtectedRoute requiredRole="admin">
              <AssessmentEditorPage />
            </ProtectedRoute>
          }
        />
        <Route path="/admin/speaking" element={<ProtectedRoute requiredRole="admin"><Studio /></ProtectedRoute>} />
        <Route path="/admin/questions" element={<QuestionsListPage />} />
        <Route
          path="/admin/questions/groups"
          element={<QuestionGroupsPage />}
        />
        <Route
          path="/admin/questions/groups/new"
          element={<QuestionGroupEditorPage />}
        />
        <Route
          path="/admin/questions/groups/:groupId"
          element={<QuestionGroupEditorPage />}
        />
        <Route
          path="/admin/questions/documents"
          element={<SharedDocumentsPage />}
        />
        <Route
          path="/admin/questions/generate"
          element={<AIGenerationPage />}
        />
        <Route
          path="/admin/questions/new"
          element={<QuestionWorkspacePage mode="create" />}
        />
        <Route
          path="/admin/questions/:id"
          element={<QuestionWorkspacePage mode="edit" />}
        />
        <Route path="/admin/exercises" element={<ExercisesListPage />} />
        <Route
          path="/admin/exercises/new"
          element={<ExerciseEditorPage mode="create" />}
        />
        <Route
          path="/admin/exercises/import"
          element={<ExerciseImportStudioPage />}
        />
        <Route
          path="/admin/exercises/import/jobs/:jobId"
          element={<ExerciseImportJobDetailPage />}
        />
        <Route path="/admin/exercises/:id" element={<ExerciseDetailPage />} />
        <Route
          path="/admin/exercises/:id/edit"
          element={<ExerciseEditorPage mode="edit" />}
        />
        <Route path="/admin/writing-tasks" element={<WritingTasksListPage />} />
        <Route path="/admin/media" element={<MediaManagerPage />} />
        <Route path="/admin/reviews" element={<ReviewsManagerPage />} />
        <Route path="/admin/audit-logs" element={<AuditLogsPage />} />
        <Route path="/admin/design-system" element={<DesignSystemPage />} />

        {/* Global UX & Error Routes */}
        <Route path="/403" element={<ForbiddenPage />} />
        <Route path="/404" element={<NotFoundPage />} />
        <Route path="/maintenance" element={<MaintenancePage />} />

        <Route path="*" element={<NotFoundPage />} />
      </Routes>
      <ReferralAttribution />
      <RouteFeedbackWidget />
    </BrowserRouter>
  );
};
