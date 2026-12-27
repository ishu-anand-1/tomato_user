import { create } from 'zustand';
import type { MenuItem } from '../types';

export interface CartEntry {
  item: MenuItem;
  quantity: number;
}

interface CartState {
  restaurantId: string | null;
  restaurantName: string | null;
  deliveryFee: number;
  entries: CartEntry[];
  addItem: (restaurantId: string, restaurantName: string, deliveryFee: number, item: MenuItem) => void;
  updateQty: (menuItemId: string, quantity: number) => void;
  removeItem: (menuItemId: string) => void;
  clearCart: () => void;
  subtotal: () => number;
  itemCount: () => number;
}

export const useCartStore = create<CartState>((set, get) => ({
  restaurantId: null,
  restaurantName: null,
  deliveryFee: 0,
  entries: [],

  addItem: (restaurantId, restaurantName, deliveryFee, item) => {
    const state = get();
    // Reset cart if switching to a different restaurant
    const baseEntries = state.restaurantId === restaurantId ? [...state.entries] : [];
    const existing = baseEntries.find((e) => e.item.id === item.id);
    if (existing) {
      existing.quantity += 1;
    } else {
      baseEntries.push({ item, quantity: 1 });
    }
    set({
      restaurantId,
      restaurantName,
      deliveryFee,
      entries: baseEntries,
    });
  },

  updateQty: (menuItemId, quantity) => {
    if (quantity <= 0) {
      get().removeItem(menuItemId);
      return;
    }
    set({
      entries: get().entries.map((e) =>
        e.item.id === menuItemId ? { ...e, quantity } : e
      ),
    });
  },

  removeItem: (menuItemId) => {
    const next = get().entries.filter((e) => e.item.id !== menuItemId);
    set({
      entries: next,
      restaurantId: next.length ? get().restaurantId : null,
      restaurantName: next.length ? get().restaurantName : null,
      deliveryFee: next.length ? get().deliveryFee : 0,
    });
  },

  clearCart: () =>
    set({ restaurantId: null, restaurantName: null, deliveryFee: 0, entries: [] }),

  subtotal: () =>
    get().entries.reduce((acc, e) => acc + parseFloat(e.item.price) * e.quantity, 0),

  itemCount: () => get().entries.reduce((acc, e) => acc + e.quantity, 0),
}));
