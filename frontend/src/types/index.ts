export type UserRole = 'CUSTOMER' | 'RESTAURANT' | 'RIDER' | 'ADMIN';

export type OrderStatus =
  | 'PLACED'
  | 'ACCEPTED'
  | 'READY'
  | 'PICKED_UP'
  | 'DELIVERED'
  | 'CANCELLED';

export type PaymentStatus = 'PENDING' | 'SUCCEEDED' | 'FAILED' | 'REFUNDED';

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  role: UserRole;
  is_active: boolean;
  customer_id: string | null;
  restaurant_id: string | null;
  rider_id: string | null;
  default_address: string | null;
  default_lat: number | null;
  default_lng: number | null;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: UserProfile;
}

export interface MenuCategory {
  id: string;
  restaurant_id: string;
  name: string;
  sort_order: number;
}

export interface MenuItem {
  id: string;
  restaurant_id: string;
  category_id: string | null;
  name: string;
  description: string | null;
  price: string;
  image_url: string | null;
  is_veg: boolean;
  is_available: boolean;
  prep_minutes: number;
}

export interface RestaurantSummary {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  cuisine_type: string;
  address: string;
  lat: number;
  lng: number;
  image_url: string | null;
  rating: string;
  avg_prep_minutes: number;
  delivery_fee: string;
  is_open: boolean;
  created_at: string;
  min_item_price?: string | null;
  matching_items?: Array<{ name: string; price: string }>;
}

export interface RestaurantDetail extends RestaurantSummary {
  categories: MenuCategory[];
  menu_items: MenuItem[];
}

export interface OrderItem {
  id: string;
  menu_item_id: string | null;
  item_name_snapshot: string;
  unit_price_snapshot: string;
  quantity: number;
  line_total: string;
}

export interface DeliveryEvent {
  id: string;
  actor_role: string;
  event_type: string;
  from_status: string | null;
  to_status: string | null;
  note: string | null;
  payload: Record<string, unknown> | null;
  created_at: string;
}

export interface Order {
  id: string;
  order_number: string;
  customer_id: string;
  restaurant_id: string;
  restaurant_name: string | null;
  assigned_rider_id: string | null;
  rider: {
    id: string;
    full_name: string | null;
    vehicle_type: string;
    vehicle_number: string | null;
    current_lat: number | null;
    current_lng: number | null;
    rating: string;
  } | null;
  status: OrderStatus;
  payment_status: PaymentStatus;
  subtotal: string;
  delivery_fee: string;
  tax: string;
  surge_multiplier: string;
  total: string;
  pickup_address: string;
  pickup_lat: number;
  pickup_lng: number;
  delivery_address: string;
  delivery_lat: number;
  delivery_lng: number;
  special_instructions: string | null;
  cancellation_reason: string | null;
  estimated_prep_minutes: number;
  delay_reason: string;
  accepted_at: string | null;
  ready_at: string | null;
  assigned_at: string | null;
  picked_up_at: string | null;
  delivered_at: string | null;
  cancelled_at: string | null;
  created_at: string;
  updated_at: string;
  items: OrderItem[];
  events: DeliveryEvent[];
}

export interface RiderProfile {
  id: string;
  user_id: string;
  full_name: string | null;
  email: string | null;
  vehicle_type: string;
  vehicle_number: string | null;
  capacity: number;
  active_orders_count: number;
  reserved_capacity_count: number;
  remaining_capacity: number;
  is_online: boolean;
  is_available: boolean;
  current_lat: number | null;
  current_lng: number | null;
  last_seen_at: string | null;
  total_deliveries: number;
  total_earnings: string;
  rating: string;
}

export interface RiderOffer {
  offer_id: string;
  order_id: string;
  status: string;
  distance_km: number;
  estimated_pickup_minutes: number;
  payout_estimate: string;
  pickup_address: string | null;
  pickup_lat: number | null;
  pickup_lng: number | null;
  delivery_address: string | null;
  delivery_lat: number | null;
  delivery_lng: number | null;
  restaurant_name: string | null;
  order_total: string | null;
  expires_at: string;
  remaining_seconds: number;
}

export interface RiderActiveOrder {
  id: string;
  order_number: string;
  status: OrderStatus;
  restaurant_name: string;
  pickup_address: string;
  pickup_lat: number;
  pickup_lng: number;
  delivery_address: string;
  delivery_lat: number;
  delivery_lng: number;
  total: string;
  assigned_at: string | null;
  picked_up_at: string | null;
  distance_to_drop_m?: number | null;
  delivery_radius_m?: number;
  within_delivery_radius?: boolean;
}

export interface AvailableReadyOrder {
  order_id: string;
  order_number: string;
  status: OrderStatus;
  restaurant_name: string;
  pickup_address: string;
  pickup_lat: number;
  pickup_lng: number;
  delivery_address: string;
  delivery_lat: number;
  delivery_lng: number;
  order_total: string;
  payout_estimate: string;
  distance_km: number | null;
  estimated_pickup_minutes: number | null;
  my_offer_id: string | null;
  ready_at: string | null;
  can_accept: boolean;
  reason_cannot_accept: string | null;
}

export interface NotificationItem {
  id: string;
  order_id: string | null;
  type: string;
  title: string;
  message: string;
  is_read: boolean;
  data: Record<string, unknown> | null;
  created_at: string;
}

export interface ToolCallTrace {
  tool: string;
  arguments: Record<string, unknown>;
  result: Record<string, unknown>;
}

export interface SupportOrderCard {
  id: string;
  order_number: string;
  restaurant_name: string | null;
  status: string;
  payment_status: string;
  total: string;
  created_at: string;
}

export interface PendingAction {
  action: 'mark_order_ready' | 'confirm_order_pickup';
  order_id: string;
  order_number: string;
  label: string;
  target_status: string;
  description: string;
}

export interface AIHealthResponse {
  ai_enabled: boolean;
  provider: string;
  model: string;
  key_configured: boolean;
  fallback_enabled: boolean;
  timeout_seconds: number;
  max_retries: number;
  status: 'ready' | 'fallback_mode' | 'disabled' | 'degraded';
  status_label: string;
  last_error_code: string | null;
}

export interface RecommendedDishCard {
  menu_item_id: string;
  name: string;
  description: string | null;
  price: string;
  image_url: string | null;
  is_veg: boolean;
  is_available: boolean;
  prep_minutes: number;
  restaurant_id: string;
  restaurant_name: string;
  restaurant_open: boolean;
  restaurant_rating: string | null;
  delivery_fee: string;
  distance_km: number | null;
  tags: string[];
  match_reason: string;
  relevance_score: number;
  is_alternative: boolean;
}

export interface CartActionPayload {
  menu_item_id: string;
  restaurant_id: string;
  restaurant_name: string;
  delivery_fee: number;
  quantity: number;
  requires_confirmation: boolean;
  item: RecommendedDishCard;
}

export interface FoodIntentOut {
  intent: string;
  food_category: string | null;
  main_ingredient: string | null;
  cuisine: string | null;
  flavor_preferences: string[];
  texture_preferences: string[];
  cooking_style: string | null;
  spice_level: string | null;
  dietary_preference: string | null;
  budget_max: number | null;
  meal_type: string | null;
  excluded_ingredients: string[];
  language: string;
  needs_clarification: boolean;
}

export interface SupportAskResponse {
  conversation_id: string;
  answer: string;
  order_id: string | null;
  order_number?: string | null;
  order_context_mode?: string;
  data_source?: string;
  ambiguous_orders?: SupportOrderCard[];
  recommendations?: RecommendedDishCard[];
  cart_action?: CartActionPayload | null;
  parsed_intent?: FoodIntentOut | null;
  pending_action?: PendingAction | null;
  delay_classification: string | null;
  language_detected?: string;
  provider: string;
  provider_status?: 'live' | 'fallback' | 'disabled' | 'error';
  assistant_role?: UserRole;
  grounded: boolean;
  tool_calls: ToolCallTrace[];
  created_at: string;
}

export interface AdminMetrics {
  total_orders: number;
  active_orders: number;
  completed_orders: number;
  cancelled_orders: number;
  delayed_orders: number;
  active_riders: number;
  offline_riders: number;
  available_riders: number;
  total_restaurants: number;
  total_customers: number;
  revenue: string;
  avg_delivery_minutes: number | null;
  dispatch_success_rate: number | null;
  surge_info: {
    multiplier: number;
    tier: string;
    demand_supply_ratio: number;
    pending_demand_orders: number;
    available_riders: number;
    formula: string;
  };
  status_distribution: { status: string; count: number }[];
  delay_distribution: { reason: string; count: number }[];
  orders_over_time: { date: string; orders: number }[];
  revenue_over_time: { date: string; revenue: number }[];
  system_health: {
    postgresql: string;
    redis: string;
    ai_provider: string;
    eval_mode: boolean;
  };
}
