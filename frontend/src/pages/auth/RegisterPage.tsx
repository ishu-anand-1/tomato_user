import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { zodResolver } from '@hookform/resolvers/zod';
import { ArrowRight, Eye, EyeOff, Loader2 } from 'lucide-react';
import { api, extractApiError } from '../../services/api';
import { useAuthStore } from '../../store/useAuthStore';
import { getHomeForRole } from '../../app/ProtectedRoute';
import { BrandLogo } from '../../components/ui/Primitives';
import { FOOD_PHOTOS, FoodImage } from '../../components/common/FoodMedia';
import type { AuthResponse } from '../../types';

const registerSchema = z.object({
  full_name: z.string().min(2, 'Enter your full name'),
  email: z.string().email('Enter a valid email address'),
  password: z.string().min(8, 'Password must be at least 8 characters'),
  phone: z.string().optional(),
  role: z.enum(['CUSTOMER', 'RESTAURANT', 'RIDER']),
  restaurant_name: z.string().optional(),
  restaurant_address: z.string().optional(),
  vehicle_number: z.string().optional(),
  default_address: z.string().optional(),
});

type RegisterForm = z.infer<typeof registerSchema>;

export const RegisterPage: React.FC = () => {
  const navigate = useNavigate();
  const setAuth = useAuthStore((s) => s.setAuth);
  const [showPw, setShowPw] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    watch,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<RegisterForm>({
    resolver: zodResolver(registerSchema),
    defaultValues: { role: 'CUSTOMER' },
  });

  const selectedRole = watch('role');

  const onSubmit = async (values: RegisterForm) => {
    setServerError(null);
    try {
      const res = await api.post<AuthResponse>('/api/auth/register', values);
      setAuth(res.data);
      navigate(getHomeForRole(res.data.user.role), { replace: true });
    } catch (err) {
      setServerError(extractApiError(err));
    }
  };

  return (
    <div className="grid min-h-screen grid-cols-1 bg-ivory lg:grid-cols-12">
      <div className="forest-hero relative hidden flex-col justify-between overflow-hidden p-10 text-white lg:col-span-5 lg:flex">
        <Link to="/"><BrandLogo inverted /></Link>
        <div className="my-8">
          <span className="inline-block rounded-full bg-sunshine px-3 py-1 text-[10px] font-extrabold uppercase tracking-wider text-forest-dark">
            Join TOMATO LIVE
          </span>
          <h2 className="mt-4 text-4xl font-extrabold leading-tight">
            Order fresh, cook fast, or <span className="text-sunshine">deliver live</span>.
          </h2>
          <p className="mt-3 text-sm text-white/80">
            Choose Customer to order food, Restaurant to run kitchen ops, or Rider to accept deliveries.
          </p>
          <div className="mt-8 grid grid-cols-2 gap-3">
            <div className="h-36 overflow-hidden rounded-2xl border-2 border-white/80 shadow-floating">
              <FoodImage src={FOOD_PHOTOS.burger} alt="Burger" className="h-full w-full object-cover" />
            </div>
            <div className="h-36 overflow-hidden rounded-2xl border-2 border-white/80 shadow-floating">
              <FoodImage src={FOOD_PHOTOS.butterChicken} alt="Butter Chicken" className="h-full w-full object-cover" />
            </div>
          </div>
        </div>
        <p className="text-xs text-white/60">Admin accounts are provisioned server-side only.</p>
      </div>

      <div className="hero-mesh flex flex-col justify-between px-4 py-6 sm:px-8 lg:col-span-7">
        <div className="mx-auto flex w-full max-w-lg items-center justify-between">
          <div className="lg:hidden"><Link to="/"><BrandLogo /></Link></div>
          <Link to="/login" className="ml-auto text-xs font-semibold text-ink-muted hover:text-forest-dark">
            Already registered? <span className="font-bold text-tomato">Sign in →</span>
          </Link>
        </div>

        <div className="mx-auto my-6 w-full max-w-lg rounded-3xl border border-line bg-white p-8 shadow-floating">
          <h1 className="text-2xl font-extrabold tracking-tight text-forest-dark">Create your account</h1>
          <p className="mt-1.5 text-sm text-ink-muted">
            Select your role to launch your dedicated workspace.
          </p>

          {serverError && (
            <div className="mt-4 rounded-xl border border-[#F6C5C5] bg-[#FDECEC] px-4 py-3 text-xs font-semibold text-crimson">
              {serverError}
            </div>
          )}

          <div className="mt-5 grid grid-cols-3 gap-2 rounded-2xl border border-line bg-cream p-1.5">
            {(['CUSTOMER', 'RESTAURANT', 'RIDER'] as const).map((r) => (
              <button
                key={r}
                type="button"
                onClick={() => setValue('role', r)}
                className={`rounded-xl py-2.5 text-xs font-extrabold transition-all ${
                  selectedRole === r
                    ? 'bg-forest text-white shadow-sm'
                    : 'text-ink-muted hover:text-forest-dark'
                }`}
              >
                {r}
              </button>
            ))}
          </div>

          <form onSubmit={handleSubmit(onSubmit)} className="mt-5 space-y-4">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-bold text-forest-dark">Full Name</label>
                <input
                  {...register('full_name')}
                  placeholder="Aarav Gupta"
                  className="dark-input w-full rounded-xl px-3.5 py-2.5 text-sm"
                />
                {errors.full_name && <p className="mt-1 text-xs text-crimson">{errors.full_name.message}</p>}
              </div>
              <div>
                <label className="mb-1 block text-xs font-bold text-forest-dark">Phone (Optional)</label>
                <input
                  {...register('phone')}
                  placeholder="+91-9876543210"
                  className="dark-input w-full rounded-xl px-3.5 py-2.5 text-sm"
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-bold text-forest-dark">Email Address</label>
              <input
                type="email"
                {...register('email')}
                placeholder="you@example.com"
                className="dark-input w-full rounded-xl px-3.5 py-2.5 text-sm"
              />
              {errors.email && <p className="mt-1 text-xs text-crimson">{errors.email.message}</p>}
            </div>

            <div>
              <label className="mb-1 block text-xs font-bold text-forest-dark">Password (min 8 chars)</label>
              <div className="relative">
                <input
                  type={showPw ? 'text' : 'password'}
                  {...register('password')}
                  placeholder="Strong password"
                  className="dark-input w-full rounded-xl px-3.5 py-2.5 pr-11 text-sm"
                />
                <button
                  type="button"
                  onClick={() => setShowPw((v) => !v)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-ink-muted hover:text-forest-dark"
                >
                  {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              {errors.password && <p className="mt-1 text-xs text-crimson">{errors.password.message}</p>}
            </div>

            {selectedRole === 'CUSTOMER' && (
              <div>
                <label className="mb-1 block text-xs font-bold text-forest-dark">Default Delivery Address</label>
                <input
                  {...register('default_address')}
                  placeholder="Boring Road, Patna"
                  className="dark-input w-full rounded-xl px-3.5 py-2.5 text-sm"
                />
              </div>
            )}

            {selectedRole === 'RESTAURANT' && (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-bold text-forest-dark">Restaurant Name</label>
                  <input
                    {...register('restaurant_name')}
                    placeholder="Spice Garden"
                    className="dark-input w-full rounded-xl px-3.5 py-2.5 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-bold text-forest-dark">Restaurant Address</label>
                  <input
                    {...register('restaurant_address')}
                    placeholder="Fraser Road, Patna"
                    className="dark-input w-full rounded-xl px-3.5 py-2.5 text-sm"
                  />
                </div>
              </div>
            )}

            {selectedRole === 'RIDER' && (
              <div>
                <label className="mb-1 block text-xs font-bold text-forest-dark">Vehicle Number (Optional)</label>
                <input
                  {...register('vehicle_number')}
                  placeholder="BR-01-TL-2026"
                  className="dark-input w-full rounded-xl px-3.5 py-2.5 text-sm"
                />
              </div>
            )}

            <button
              type="submit"
              disabled={isSubmitting}
              className="btn-elastic cta-gradient flex w-full items-center justify-center gap-2 rounded-full py-3.5 text-sm font-extrabold text-white shadow-glow disabled:opacity-60"
            >
              {isSubmitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <>Create Account <ArrowRight className="h-4 w-4" /></>}
            </button>
          </form>
        </div>

        <div />
      </div>
    </div>
  );
};
