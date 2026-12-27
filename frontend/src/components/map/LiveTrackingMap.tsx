import React, { useEffect, useMemo } from 'react';
import { MapContainer, Marker, Polyline, Popup, TileLayer, useMap } from 'react-leaflet';
import L from 'leaflet';

function createPinIcon(color: string, label: string, textColor = '#FFFFFF') {
  return L.divIcon({
    className: '',
    html: `<div style="display:flex;align-items:center;justify-content:center;width:36px;height:36px;border-radius:9999px;background:${color};color:${textColor};font-size:13px;font-weight:800;border:2.5px solid #FFFFFF;box-shadow:0 6px 18px rgba(3,47,38,0.38);">${label}</div>`,
    iconSize: [36, 36],
    iconAnchor: [18, 18],
  });
}

function createBikeIcon(headingDeg: number) {
  return L.divIcon({
    className: 'tomato-bike-marker',
    html: `
      <div style="position:relative;width:44px;height:44px;display:flex;align-items:center;justify-content:center;transition:transform 450ms ease;">
        <div style="position:absolute;inset:0;border-radius:9999px;background:rgba(244,81,42,0.28);animation:ping 1.8s cubic-bezier(0,0,0.2,1) infinite;"></div>
        <div style="width:38px;height:38px;border-radius:9999px;background:linear-gradient(135deg,#F4512A,#FF7655);border:2.5px solid #FFFFFF;display:flex;align-items:center;justify-content:center;box-shadow:0 6px 20px rgba(244,81,42,0.55);transform:rotate(${Math.round(headingDeg)}deg);">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 2L19 21L12 17L5 21L12 2Z" fill="#FFFFFF" stroke="#FFFFFF"/>
          </svg>
        </div>
      </div>`,
    iconSize: [44, 44],
    iconAnchor: [22, 22],
  });
}

const FitBoundsHelper: React.FC<{ points: Array<[number, number]> }> = ({ points }) => {
  const map = useMap();
  useEffect(() => {
    if (points.length >= 2) {
      const bounds = L.latLngBounds(points);
      map.fitBounds(bounds, { padding: [48, 48], maxZoom: 15 });
    } else if (points.length === 1) {
      map.setView(points[0], 14);
    }
  }, [map, points.length]);
  return null;
};

export interface FleetRiderPin {
  id: string;
  label: string;
  lat: number;
  lng: number;
  isAvailable: boolean;
}

interface LiveTrackingMapProps {
  pickup?: { lat: number; lng: number; label?: string } | null;
  delivery?: { lat: number; lng: number; label?: string } | null;
  rider?: { lat: number; lng: number; heading?: number | null; label?: string } | null;
  routeGeometry?: Array<[number, number]> | null;
  fleetRiders?: FleetRiderPin[];
  heightClass?: string;
}

export const LiveTrackingMap: React.FC<LiveTrackingMapProps> = ({
  pickup,
  delivery,
  rider,
  routeGeometry = null,
  fleetRiders = [],
  heightClass = 'h-[360px]',
}) => {
  const pickupIcon = useMemo(() => createPinIcon('#075B43', '🍽'), []);
  const deliveryIcon = useMemo(() => createPinIcon('#FFD84D', '🏠', '#032F26'), []);
  const bikeIcon = useMemo(() => createBikeIcon(rider?.heading ?? 0), [rider?.heading]);
  const availRiderIcon = useMemo(() => createPinIcon('#075B43', '🛵'), []);
  const busyRiderIcon = useMemo(() => createPinIcon('#F4512A', '🛵'), []);

  const center: [number, number] = useMemo(() => {
    if (rider) return [rider.lat, rider.lng];
    if (pickup && delivery) {
      return [(pickup.lat + delivery.lat) / 2, (pickup.lng + delivery.lng) / 2];
    }
    if (pickup) return [pickup.lat, pickup.lng];
    if (delivery) return [delivery.lat, delivery.lng];
    if (fleetRiders.length > 0) return [fleetRiders[0].lat, fleetRiders[0].lng];
    return [25.5941, 85.1376];
  }, [pickup, delivery, rider, fleetRiders]);

  const activeRoute = useMemo<Array<[number, number]>>(() => {
    if (routeGeometry && routeGeometry.length >= 2) return routeGeometry;
    const pts: Array<[number, number]> = [];
    if (pickup) pts.push([pickup.lat, pickup.lng]);
    if (delivery) pts.push([delivery.lat, delivery.lng]);
    return pts;
  }, [routeGeometry, pickup, delivery]);

  const fitPoints = useMemo<Array<[number, number]>>(() => {
    const pts: Array<[number, number]> = [];
    if (pickup) pts.push([pickup.lat, pickup.lng]);
    if (delivery) pts.push([delivery.lat, delivery.lng]);
    if (rider) pts.push([rider.lat, rider.lng]);
    if (fleetRiders.length > 0 && pts.length === 0) {
      fleetRiders.forEach((f) => pts.push([f.lat, f.lng]));
    }
    return pts;
  }, [pickup, delivery, rider, fleetRiders]);

  return (
    <div className={`w-full overflow-hidden rounded-3xl border border-forest-border shadow-card ${heightClass}`}>
      <MapContainer center={center} zoom={13} scrollWheelZoom={false} className="h-full w-full">
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <FitBoundsHelper points={fitPoints} />

        {activeRoute.length >= 2 && (
          <>
            <Polyline
              positions={activeRoute}
              pathOptions={{ color: '#075B43', weight: 7, opacity: 0.2 }}
            />
            <Polyline
              positions={activeRoute}
              pathOptions={{
                color: '#075B43',
                weight: 4,
                opacity: 0.92,
                dashArray: routeGeometry ? undefined : '8 8',
              }}
            />
          </>
        )}

        {pickup && (
          <Marker position={[pickup.lat, pickup.lng]} icon={pickupIcon}>
            <Popup>{pickup.label || 'Restaurant Pickup'}</Popup>
          </Marker>
        )}

        {delivery && (
          <Marker position={[delivery.lat, delivery.lng]} icon={deliveryIcon}>
            <Popup>{delivery.label || 'Customer Delivery'}</Popup>
          </Marker>
        )}

        {rider && (
          <Marker position={[rider.lat, rider.lng]} icon={bikeIcon}>
            <Popup>{rider.label || 'Delivery Bike (Live GPS)'}</Popup>
          </Marker>
        )}

        {fleetRiders.map((fr) => (
          <Marker
            key={fr.id}
            position={[fr.lat, fr.lng]}
            icon={fr.isAvailable ? availRiderIcon : busyRiderIcon}
          >
            <Popup>
              <div className="text-xs font-medium">
                <p className="font-bold">{fr.label}</p>
                <p>{fr.isAvailable ? 'Available' : 'Busy / Reserved'}</p>
              </div>
            </Popup>
          </Marker>
        ))}
      </MapContainer>
    </div>
  );
};
