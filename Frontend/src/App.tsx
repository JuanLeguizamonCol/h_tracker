import { Toaster } from "@/components/ui/toaster";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider } from "@/contexts/AuthContext";
import { MainLayout } from "@/components/layout/MainLayout";
import { AdminGuard } from "@/components/AdminGuard";
import { SectionGuard } from "@/components/SectionGuard";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { lazy, Suspense } from "react";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const Timesheet = lazy(() => import("./pages/Timesheet"));
const History = lazy(() => import("./pages/History"));
const Projects = lazy(() => import("./pages/Projects"));
const Clients = lazy(() => import("./pages/Clients"));
const Employees = lazy(() => import("./pages/Employees"));
const Invoices = lazy(() => import("./pages/Invoices"));
const InvoiceEditPage = lazy(() => import("./pages/invoices/InvoiceEditPage"));
const InvoiceNewPage = lazy(() => import("./pages/invoices/InvoiceNewPage"));
const InvoiceManualPage = lazy(() => import("./pages/invoices/InvoiceManualPage"));
const InvoiceDetailPage = lazy(() => import("./pages/invoices/InvoiceDetailPage"));
const ProjectNewPage = lazy(() => import("./pages/projects/ProjectNewPage"));
const MigrateHoursPage = lazy(() => import("./pages/projects/MigrateHoursPage"));
const ClientFormPage = lazy(() => import("./pages/clients/ClientFormPage"));
const EmployeeFormPage = lazy(() => import("./pages/employees/EmployeeFormPage"));
const EmployeeProfilePage = lazy(() => import("./pages/employees/EmployeeProfilePage"));
const ProjectDetailPage = lazy(() => import("./pages/projects/ProjectDetailPage"));
const ProjectEditPage = lazy(() => import("./pages/projects/ProjectEditPage"));
const Reports = lazy(() => import("./pages/Reports"));
const StaffingPage = lazy(() => import("./pages/StaffingPage"));
const PerformanceReviews = lazy(() => import("./pages/PerformanceReviews"));
const ProjectReviewsPage = lazy(() => import("./pages/reviews/ProjectReviewsPage"));
const PerformanceReviewPage = lazy(() => import("./pages/reviews/PerformanceReviewPage"));
const ProfilePage = lazy(() => import("./pages/profile/ProfilePage"));
const NotFound = lazy(() => import("./pages/NotFound"));
const Auth = lazy(() => import("./pages/Auth"));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 1000 * 60 * 2,      // 2 min — no refetch si los datos son recientes
      gcTime: 1000 * 60 * 10,        // 10 min en cache
      retry: 1,
      refetchOnWindowFocus: false,   // no refetch al volver al tab
    },
  },
});

const App = () => (
  <QueryClientProvider client={queryClient}>
    <TooltipProvider>
      <AuthProvider>
        <Toaster />
        <Sonner />
        <BrowserRouter>
          <Suspense fallback={null}>
            <Routes>
              <Route path="/auth" element={<Auth />} />
              <Route path="/" element={<ProtectedRoute><MainLayout><SectionGuard section="dashboard"><Dashboard /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/timesheet" element={<ProtectedRoute><MainLayout><SectionGuard section="timesheet"><Timesheet /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/history" element={<ProtectedRoute><MainLayout><SectionGuard section="history"><History /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/projects" element={<ProtectedRoute><MainLayout><SectionGuard section="projects"><Projects /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/projects/new" element={<ProtectedRoute><MainLayout><SectionGuard section="projects" level="edit"><ProjectNewPage /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/projects/migrate-hours" element={<ProtectedRoute><MainLayout><SectionGuard section="projects" level="edit"><MigrateHoursPage /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/projects/:projectId/edit" element={<ProtectedRoute><MainLayout><AdminGuard><ProjectEditPage /></AdminGuard></MainLayout></ProtectedRoute>} />
              <Route path="/projects/:projectId" element={<ProtectedRoute><MainLayout><SectionGuard section="projects"><ProjectDetailPage /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/clients" element={<ProtectedRoute><MainLayout><SectionGuard section="clients"><Clients /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/clients/new" element={<ProtectedRoute><MainLayout><SectionGuard section="clients" level="edit"><ClientFormPage /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/clients/:clientId/edit" element={<ProtectedRoute><MainLayout><SectionGuard section="clients" level="edit"><ClientFormPage /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/employees" element={<ProtectedRoute><MainLayout><SectionGuard section="employees"><Employees /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/employees/new" element={<ProtectedRoute><MainLayout><SectionGuard section="employees" level="edit"><EmployeeFormPage /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/employees/:employeeId" element={<ProtectedRoute><MainLayout><SectionGuard section="employees"><EmployeeProfilePage /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/employees/:employeeId/edit" element={<ProtectedRoute><MainLayout><SectionGuard section="employees" level="edit"><EmployeeFormPage /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/staffing" element={<ProtectedRoute><MainLayout><SectionGuard section="staffing"><StaffingPage /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/invoices" element={<ProtectedRoute><MainLayout><SectionGuard section="invoices"><Invoices /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/invoices/new" element={<ProtectedRoute><MainLayout><SectionGuard section="invoices" level="edit"><InvoiceNewPage /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/invoices/new/manual" element={<ProtectedRoute><MainLayout><SectionGuard section="invoices" level="edit"><InvoiceManualPage /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/invoices/:invoiceId/edit" element={<ProtectedRoute><MainLayout><SectionGuard section="invoices" level="edit"><InvoiceEditPage /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/invoices/:invoiceId" element={<ProtectedRoute><MainLayout><SectionGuard section="invoices"><InvoiceDetailPage /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/reports" element={<ProtectedRoute><MainLayout><SectionGuard section="reports"><Reports /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/reviews" element={<ProtectedRoute><MainLayout><SectionGuard section="reviews"><PerformanceReviews /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/reviews/projects/:projectId" element={<ProtectedRoute><MainLayout><SectionGuard section="reviews" level="edit"><ProjectReviewsPage /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/reviews/:reviewId" element={<ProtectedRoute><MainLayout><SectionGuard section="reviews"><PerformanceReviewPage /></SectionGuard></MainLayout></ProtectedRoute>} />
              <Route path="/profile" element={<ProtectedRoute><MainLayout><SectionGuard section="profile"><ProfilePage /></SectionGuard></MainLayout></ProtectedRoute>} />
              {/* Legacy routes */}
              <Route path="/historial" element={<Navigate to="/history" replace />} />
              <Route path="/proyectos" element={<Navigate to="/projects" replace />} />
              <Route path="/clientes" element={<Navigate to="/clients" replace />} />
              <Route path="/empleados" element={<Navigate to="/employees" replace />} />
              <Route path="/facturacion" element={<Navigate to="/invoices" replace />} />
              <Route path="/billing" element={<Navigate to="/invoices" replace />} />
              <Route path="*" element={<NotFound />} />
            </Routes>
          </Suspense>
        </BrowserRouter>
      </AuthProvider>
    </TooltipProvider>
  </QueryClientProvider>
);

export default App;
