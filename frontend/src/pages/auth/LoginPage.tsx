import React, { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { zodResolver } from '@hookform/resolvers/zod';
import { ArrowRight, Eye, EyeOff, Loader2, ShieldCheck } from 'lucide-react';
import { api, extractApiError } from '../../services/api';
import { useAuthStore } from '../../store/useAuthStore';
import { getHomeForRole } from '../../app/ProtectedRoute';
import { BrandLogo } from '../../components/ui/Primitives';
import { FOOD_PHOTOS, FoodImage } from '../../components/common/FoodMedia';
import type { AuthResponse } from '../../types';

const loginSchema = z.object({
  email: z.string().email('Enter a valid email address'),
  password: z.string().min(1, 'Password is required'),
});

type LoginForm = z.infer<typeof loginSchema>;

export const LoginPage: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const setAuth = useAuthStore((s) => s.setAuth);
  const [showPw, setShowPw] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginForm>({ resolver: zodResolver(loginSchema) });

  const onSubmit = async (values: LoginForm) => {
    setServerError(null);
    try {
      const res = await api.post<AuthResponse>('/api/auth/login', values);
      setAuth(res.data);
      const from = (location.state as { from?: string } | null)?.from;
      navigate(from || getHomeForRole(res.data.user.role), { replace: true });
    } catch (err) {
      setServerError(extractApiError(err));
    }
  };

  return (
    <div className="grid min-h-screen grid-cols-1 bg-ivory lg:grid-cols-12">
      {/* Left Forest Green Food Showcase */}
      <div className="forest-hero relative hidden flex-col justify-between overflow-hidden p-10 text-white lg:col-span-5 lg:flex">
        <Link to="/"><BrandLogo inverted /></Link>
        <div className="my-10">
          <span className="inline-block rounded-full bg-sunshine px-3 py-1 text-[10px] font-extrabold uppercase tracking-wider text-forest-dark">
            Fresh Food. Fast Delivery.
          </span>
          <h2 className="mt-4 text-4xl font-extrabold leading-tight">
            Delicious meals, <span className="text-sunshine">live</span> at your doorstep.
          </h2>
          <p className="mt-3 text-sm text-white/80">
            One secure portal for customers, partner restaurants, delivery riders, and operations teams.
          </p>
          <div className="mt-8 grid grid-cols-2 gap-3">
            <div className="h-36 overflow-hidden rounded-2xl border-2 border-white/80 shadow-floating">
              <FoodImage src={FOOD_PHOTOS.biryani} alt="Biryani" className="h-full w-full object-cover" />
            </div>
            <div className="h-36 overflow-hidden rounded-2xl border-2 border-white/80 shadow-floating">
              <FoodImage src={FOOD_PHOTOS.pizza} alt="Pizza" className="h-full w-full object-cover" />
            </div>
          </div>
        </div>
        <p className="text-xs text-white/60">© {new Date().getFullYear()} TOMATO LIVE</p>
      </div>

      {/* Right Clean Sign-In Form */}
      <div className="hero-mesh flex flex-col justify-between px-4 py-6 sm:px-8 lg:col-span-7">
        <div className="mx-auto flex w-full max-w-md items-center justify-between lg:max-w-lg">
          <div className="lg:hidden"><Link to="/"><BrandLogo /></Link></div>
          <Link to="/register" className="ml-auto text-xs font-semibold text-ink-muted hover:text-forest-dark">
            New here? <span className="font-bold text-tomato">Create account →</span>
          </Link>
        </div>

        <div className="mx-auto my-8 w-full max-w-md rounded-3xl border border-line bg-white p-8 shadow-floating">
          <div className="mb-5 inline-flex items-center gap-1.5 rounded-full border border-forest-border bg-forest-soft px-3 py-1 text-[10px] font-bold uppercase tracking-wider text-forest">
            <ShieldCheck className="h-3.5 w-3.5" /> Secure JWT Session
          </div>
          <h1 className="text-2xl font-extrabold tracking-tight text-forest-dark">Welcome back</h1>
          <p className="mt-1.5 text-sm text-ink-muted">
            Sign in to your TOMATO LIVE account.
          </p>
          <div className="mt-3 flex flex-wrap gap-1.5">
            {['Customer', 'Restaurant', 'Rider', 'Admin'].map((r) => (
              <span key={r} className="rounded-full border border-line bg-cream px-2.5 py-0.5 text-[10px] font-bold text-forest-dark">
                {r}
              </span>
            ))}
          </div>

          {serverError && (
            <div className="mt-5 rounded-xl border border-[#F6C5C5] bg-[#FDECEC] px-4 py-3 text-xs font-semibold text-crimson">
              {serverError}
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="mt-6 space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-bold text-forest-dark">Email Address</label>
              <input
                type="email"
                autoComplete="email"
                {...register('email')}
                placeholder="you@example.com"
                className="dark-input w-full rounded-xl px-4 py-2.5 text-sm"
              />
              {errors.email && <p className="mt-1 text-xs text-crimson">{errors.email.message}</p>}
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <label className="text-xs font-bold text-forest-dark">Password</label>
                <Link to="/forgot-password" className="text-xs font-bold text-forest hover:text-tomato">
                  Forgot?
                </Link>
              </div>
              <div className="relative">
                <input
                  type={showPw ? 'text' : 'password'}
                  autoComplete="current-password"
                  {...register('password')}
                  placeholder="••••••••"
                  className="dark-input w-full rounded-xl px-4 py-2.5 pr-11 text-sm"
                />
                <button
                  type="button"
                  onClick={() => setShowPw((v) => !v)}
                  aria-label="Toggle password visibility"
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-ink-muted hover:text-forest-dark"
                >
                  {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              {errors.password && <p className="mt-1 text-xs text-crimson">{errors.password.message}</p>}
            </div>

            <button
              type="submit"
              disabled={isSubmitting}
              className="btn-elastic cta-gradient flex w-full items-center justify-center gap-2 rounded-full py-3.5 text-sm font-extrabold text-white shadow-glow disabled:opacity-60"
            >
              {isSubmitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <>Sign In <ArrowRight className="h-4 w-4" /></>}
            </button>
          </form>

          <p className="mt-6 text-center text-xs text-ink-muted">
            New to TOMATO LIVE?{' '}
            <Link to="/register" className="font-bold text-tomato hover:underline">
              Create an account
            </Link>
          </p>
        </div>

        <div />
      </div>
    </div>
  );
};
