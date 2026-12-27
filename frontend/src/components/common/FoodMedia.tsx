import React, { useState } from 'react';
import { UtensilsCrossed } from 'lucide-react';

/**
 * Verified, high-resolution category-specific food photography fallbacks.
 * Database image_url values ALWAYS take precedence whenever present.
 */
export const FOOD_PHOTOS = {
  butterChicken:
    'https://images.unsplash.com/photo-1603894584373-5ac82b2ae398?auto=format&fit=crop&w=900&q=80',
  biryani:
    'https://images.unsplash.com/photo-1563379091339-03246963d96f?auto=format&fit=crop&w=900&q=80',
  friedChicken:
    'https://images.unsplash.com/photo-1562967914-608f82629710?auto=format&fit=crop&w=900&q=80',
  chickenCurry:
    'https://images.unsplash.com/photo-1742599361498-79824d24e355?auto=format&fit=crop&w=900&q=80',
  burger:
    'https://images.unsplash.com/photo-1568901346375-23c9450c58cd?auto=format&fit=crop&w=900&q=80',
  pizza:
    'https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=900&q=80',
  pizzaSlice:
    'https://images.unsplash.com/photo-1565299624946-b28f40a0ae38?auto=format&fit=crop&w=900&q=80',
  sandwich:
    'https://images.unsplash.com/photo-1475090169767-40ed8d18f67d?auto=format&fit=crop&w=900&q=80',
  roll:
    'https://images.unsplash.com/photo-1581570378527-9585a11deea2?auto=format&fit=crop&w=900&q=80',
  chinese:
    'https://images.unsplash.com/photo-1585032226651-759b368d7246?auto=format&fit=crop&w=900&q=80',
  salad:
    'https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&w=900&q=80',
  dessert:
    'https://images.unsplash.com/photo-1551024709-8f23befc6f87?auto=format&fit=crop&w=900&q=80',
  beverage:
    'https://images.unsplash.com/photo-1544145945-f90425340c7e?auto=format&fit=crop&w=900&q=80',
} as const;

export const CATEGORY_CARDS = [
  { label: 'Chicken', query: 'chicken', photo: FOOD_PHOTOS.butterChicken, bg: 'bg-[#FFF3E6]', accent: 'text-[#C8431B]' },
  { label: 'Biryani', query: 'biryani', photo: FOOD_PHOTOS.biryani, bg: 'bg-[#FFF9DB]', accent: 'text-[#8C6200]' },
  { label: 'Burgers', query: 'burger', photo: FOOD_PHOTOS.burger, bg: 'bg-[#FFEFE8]', accent: 'text-[#C43B1B]' },
  { label: 'Pizza', query: 'pizza', photo: FOOD_PHOTOS.pizza, bg: 'bg-[#EBF7F2]', accent: 'text-[#075B43]' },
  { label: 'Chinese', query: 'noodle', photo: FOOD_PHOTOS.chinese, bg: 'bg-[#F3F5EC]', accent: 'text-[#31552B]' },
  { label: 'Rolls', query: 'roll', photo: FOOD_PHOTOS.roll, bg: 'bg-[#FFF4DF]', accent: 'text-[#9A5B06]' },
  { label: 'Desserts', query: 'dessert', photo: FOOD_PHOTOS.dessert, bg: 'bg-[#FDECEF]', accent: 'text-[#A62C46]' },
  { label: 'Beverages', query: 'drink', photo: FOOD_PHOTOS.beverage, bg: 'bg-[#EBF5F8]', accent: 'text-[#145B6E]' },
] as const;

export function resolveFoodImage(
  dbUrl: string | null | undefined,
  name: string,
  cuisineOrCategory?: string | null
): string {
  if (dbUrl && dbUrl.trim().length > 0 && /^https?:\/\//i.test(dbUrl.trim())) {
    return dbUrl.trim();
  }
  const haystack = `${name} ${cuisineOrCategory || ''}`.toLowerCase();
  if (/butter\s*chicken|makhani|malai|tikka\s*masala|korma|lababdar/.test(haystack)) {
    return FOOD_PHOTOS.butterChicken;
  }
  if (/biryani|pulao|rice\s*bowl|hyderabadi|dum/.test(haystack)) {
    return FOOD_PHOTOS.biryani;
  }
  if (/lollipop|lolipop|fried\s*chicken|wings|crispy|strip|nugget|broast|kfc/.test(haystack)) {
    return FOOD_PHOTOS.friedChicken;
  }
  if (/burger|smash|patty|whopper/.test(haystack)) {
    return FOOD_PHOTOS.burger;
  }
  if (/margherita|pepperoni|farmhouse/.test(haystack)) {
    return FOOD_PHOTOS.pizzaSlice;
  }
  if (/pizza|flatbread|crust/.test(haystack)) {
    return FOOD_PHOTOS.pizza;
  }
  if (/sandwich|sub|panini|toast/.test(haystack)) {
    return FOOD_PHOTOS.sandwich;
  }
  if (/roll|wrap|kathi|shawarma|frankie|paratha/.test(haystack)) {
    return FOOD_PHOTOS.roll;
  }
  if (/noodle|chowmein|hakka|chinese|manchurian|momos|ramen|fried\s*rice|chilli/.test(haystack)) {
    return FOOD_PHOTOS.chinese;
  }
  if (/salad|bowl|healthy|keto|sprouts|veg\s*bowl/.test(haystack)) {
    return FOOD_PHOTOS.salad;
  }
  if (/cake|brownie|ice\s*cream|dessert|sweet|gulab|jamun|donut|waffle|pastry/.test(haystack)) {
    return FOOD_PHOTOS.dessert;
  }
  if (/coffee|tea|chai|shake|juice|drink|cola|soda|mojito|cold\s*brew|beverage|lassi/.test(haystack)) {
    return FOOD_PHOTOS.beverage;
  }
  if (/chicken|curry|mutton|paneer|masala|gravy|indian|tandoor|kabab|kebab/.test(haystack)) {
    return FOOD_PHOTOS.chickenCurry;
  }
  return FOOD_PHOTOS.pizzaSlice;
}

export function resolveRestaurantImage(
  dbUrl: string | null | undefined,
  name: string,
  cuisineType?: string | null
): string {
  return resolveFoodImage(dbUrl, name, cuisineType);
}

interface FoodImageProps {
  src: string | null | undefined;
  alt: string;
  hint?: string | null;
  className?: string;
  containerClassName?: string;
  loading?: 'lazy' | 'eager';
}

export const FoodImage: React.FC<FoodImageProps> = ({
  src,
  alt,
  hint,
  className = 'h-full w-full object-cover',
  containerClassName = 'h-full w-full',
  loading = 'lazy',
}) => {
  const [failed, setFailed] = useState(false);
  const resolved = resolveFoodImage(src, alt, hint);

  if (failed) {
    return (
      <div
        className={`flex flex-col items-center justify-center bg-gradient-to-br from-[#075B43] to-[#032F26] px-3 text-center text-white ${containerClassName}`}
        role="img"
        aria-label={alt}
      >
        <div className="mb-1.5 flex h-10 w-10 items-center justify-center rounded-2xl bg-white/15 text-[#FFD84D]">
          <UtensilsCrossed className="h-5 w-5" />
        </div>
        <span className="line-clamp-1 text-[11px] font-bold tracking-wide text-white/90">
          {alt}
        </span>
      </div>
    );
  }

  return (
    <img
      src={resolved}
      alt={alt}
      loading={loading}
      decoding="async"
      onError={() => setFailed(true)}
      className={className}
    />
  );
};
