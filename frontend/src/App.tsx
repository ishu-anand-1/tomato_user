import React, { useEffect } from 'react';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { QueryClientProvider } from '@tanstack/react-query';
import { queryClient } from './services/queryClient';
import { useAuthStore } from './store/useAuthStore';
import { ProtectedRoute } from './app/ProtectedRoute';
import { ErrorBoundary, NotFoundPage } from './components/common/ErrorBoundary';

import { LandingPage } from './pages/LandingPage';
import { LoginPage } from './pages/auth/LoginPage';
import { RegisterPage } from './pages/auth/RegisterPage';
import { ForgotPasswordPage, ResetPasswordPage } from './pages/auth/PasswordResetPages';
import { CustomerDashboardPage } from './pages/customer/CustomerDashboardPage';
import { RestaurantsPage } from './pages/customer/RestaurantsPage';
import { RestaurantDetailPage } from './pages/customer/RestaurantDetailPage';
import { CartPage, CheckoutPage } from './pages/customer/CartCheckoutPages';
import {
  CustomerOrderDetailPage,
  CustomerOrdersPage,
  CustomerOrderTrackPage,
  CustomerProfilePage,
} from './pages/customer/CustomerOrdersPages';
import { RestaurantDashboardPage } from './pages/restaurant/RestaurantDashboardPage';
import { RiderDashboardPage } from './pages/rider/RiderDashboardPage';
import { AdminDashboardPage } from './pages/admin/AdminDashboardPage';
import { SupportPage } from './pages/support/SupportPage';
import { DeveloperDocsPage } from './pages/developer/DeveloperDocsPage';

const SessionBootstrap: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const initSession = useAuthStore((s) => s.initSession);
  useEffect(() => {
    initSession();
  }, [initSession]);
  return <>{children}</>;
};

export const App: React.FC = () => {
  return (
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <SessionBootstrap>
            <Routes>
            {/* Public */}
            <Route path="/" element={<LandingPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/forgot-password" element={<ForgotPasswordPage />} />
            <Route path="/reset-password" element={<ResetPasswordPage />} />
            <Route path="/developer/docs" element={<DeveloperDocsPage />} />

            {/* Customer */}
            <Route
              path="/customer/dashboard"
              element={
                <ProtectedRoute allowedRoles={['CUSTOMER']}>
                  <CustomerDashboardPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/customer/restaurants"
              element={
                <ProtectedRoute allowedRoles={['CUSTOMER', 'ADMIN']}>
                  <RestaurantsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/customer/restaurants/:id"
              element={
                <ProtectedRoute allowedRoles={['CUSTOMER', 'ADMIN']}>
                  <RestaurantDetailPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/customer/cart"
              element={
                <ProtectedRoute allowedRoles={['CUSTOMER']}>
                  <CartPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/customer/checkout"
              element={
                <ProtectedRoute allowedRoles={['CUSTOMER']}>
                  <CheckoutPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/customer/orders"
              element={
                <ProtectedRoute allowedRoles={['CUSTOMER']}>
                  <CustomerOrdersPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/customer/orders/:id"
              element={
                <ProtectedRoute allowedRoles={['CUSTOMER', 'ADMIN']}>
                  <CustomerOrderDetailPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/customer/orders/:id/track"
              element={
                <ProtectedRoute allowedRoles={['CUSTOMER', 'ADMIN', 'RESTAURANT', 'RIDER']}>
                  <CustomerOrderTrackPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/customer/profile"
              element={
                <ProtectedRoute allowedRoles={['CUSTOMER', 'RESTAURANT', 'RIDER', 'ADMIN']}>
                  <CustomerProfilePage />
                </ProtectedRoute>
              }
            />

            {/* Restaurant */}
            <Route
              path="/restaurant/dashboard"
              element={
                <ProtectedRoute allowedRoles={['RESTAURANT']}>
                  <RestaurantDashboardPage />
                </ProtectedRoute>
              }
            />

            {/* Rider */}
            <Route
              path="/rider/dashboard"
              element={
                <ProtectedRoute allowedRoles={['RIDER']}>
                  <RiderDashboardPage />
                </ProtectedRoute>
              }
            />

            {/* Admin */}
            <Route
              path="/admin/dashboard"
              element={
                <ProtectedRoute allowedRoles={['ADMIN']}>
                  <AdminDashboardPage />
                </ProtectedRoute>
              }
            />

            {/* AI Support */}
            <Route
              path="/support"
              element={
                <ProtectedRoute>
                  <SupportPage />
                </ProtectedRoute>
              }
            />

              <Route path="*" element={<NotFoundPage />} />
            </Routes>
          </SessionBootstrap>
        </BrowserRouter>
      </QueryClientProvider>
    </ErrorBoundary>
  );
};

export default App;
