import { describe, expect, it, beforeEach } from 'vitest';
import { useCartStore } from '../store/useCartStore';
import type { MenuItem } from '../types';

const sampleItem = (id: string, price: string, restaurantId = 'r1'): MenuItem => ({
  id,
  restaurant_id: restaurantId,
  category_id: null,
  name: `Dish ${id}`,
  description: null,
  price,
  image_url: null,
  is_veg: true,
  is_available: true,
  prep_minutes: 15,
});

describe('useCartStore', () => {
  beforeEach(() => {
    useCartStore.getState().clearCart();
  });

  it('adds items, updates quantity, and computes subtotal accurately', () => {
    const store = useCartStore.getState();
    store.addItem('r1', 'Saffron Hearth', 35, sampleItem('m1', '250.00'));
    store.addItem('r1', 'Saffron Hearth', 35, sampleItem('m1', '250.00'));
    store.addItem('r1', 'Saffron Hearth', 35, sampleItem('m2', '100.00'));

    expect(useCartStore.getState().itemCount()).toBe(3);
    expect(useCartStore.getState().subtotal()).toBe(600);

    useCartStore.getState().updateQty('m1', 1);
    expect(useCartStore.getState().subtotal()).toBe(350);
  });

  it('resets cart cleanly when switching restaurants', () => {
    useCartStore.getState().addItem('r1', 'Kitchen A', 30, sampleItem('m1', '200.00', 'r1'));
    useCartStore.getState().addItem('r2', 'Kitchen B', 40, sampleItem('m2', '300.00', 'r2'));

    expect(useCartStore.getState().restaurantId).toBe('r2');
    expect(useCartStore.getState().itemCount()).toBe(1);
    expect(useCartStore.getState().subtotal()).toBe(300);
  });
});
