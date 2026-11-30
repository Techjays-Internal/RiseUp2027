"use client";

import "leaflet/dist/leaflet.css";
import L from "leaflet";
import Link from "next/link";
import { MapContainer, Marker, Popup, TileLayer } from "react-leaflet";
import { TerritoryOutlet } from "../lib/api";

// divIcon = inline HTML marker — avoids Leaflet's default icon-image bundling
// problem, and renders from CSS alone (no external marker PNG to fetch).
function markerIcon(outletType: string): L.DivIcon {
  const color =
    outletType === "chemist" ? "#2f5d4c" : outletType === "wholesale" ? "#b5491e" : "#1a1a1a";
  return L.divIcon({
    className: "outlet-marker",
    html: `<span style="background:${color}"></span>`,
    iconSize: [18, 18],
    iconAnchor: [9, 9],
    popupAnchor: [0, -9],
  });
}

export default function TerritoryMap({
  outlets,
  center,
}: {
  outlets: TerritoryOutlet[];
  center: [number, number];
}) {
  return (
    <MapContainer
      center={center}
      zoom={12}
      scrollWheelZoom={false}
      style={{ height: "420px", width: "100%", borderRadius: "10px" }}
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      {outlets.map((o) => (
        <Marker key={o.outlet_id} position={[o.lat, o.lng]} icon={markerIcon(o.outlet_type)}>
          <Popup>
            <strong>{o.name}</strong>
            <br />
            {o.outlet_type} · {o.monthly_footfall} monthly footfall
            <br />
            Assigned SO: {o.assigned_so_name ?? "—"}
            <br />
            <Link href={`/manager/outlet/${o.outlet_id}`}>View shop details →</Link>
          </Popup>
        </Marker>
      ))}
    </MapContainer>
  );
}
