import React, { useState, useEffect } from 'react';
import { MapContainer, TileLayer, Marker, Popup, Polyline, Circle, useMap } from 'react-leaflet';
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { 
  Server, 
  Zap, 
  Shield, 
  AlertTriangle, 
  CheckCircle, 
  Radio,
  Factory,
  Droplet,
  Database,
  DollarSign,
  Truck,
  Heart,
  Building,
  Wheat
} from "lucide-react";
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';

// Fix for default marker icons in react-leaflet
delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-icon-2x.png',
  iconUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-icon.png',
  shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-shadow.png',
});

const SECTOR_COLORS = {
  "Energy": "#fbbf24",
  "Water and Wastewater Systems": "#3b82f6",
  "Communications": "#8b5cf6",
  "Financial Services": "#10b981",
  "Transportation Systems": "#f59e0b",
  "Healthcare and Public Health": "#ef4444",
  "Food and Agriculture": "#84cc16",
  "Information Technology": "#06b6d4",
  "Chemical": "#f97316",
  "Critical Manufacturing": "#6366f1",
  "Defense Industrial Base": "#991b1b",
  "Emergency Services": "#dc2626",
  "Government Facilities": "#475569",
  "Dams": "#0ea5e9",
  "Nuclear Reactors, Materials, and Waste": "#7c3aed",
  "Commercial Facilities": "#64748b"
};

const STATUS_COLORS = {
  green: "#10b981",
  yellow: "#fbbf24",
  red: "#ef4444",
  unknown: "#6b7280",
  offline: "#1f2937",
  online: "#10b981",
  degraded: "#fbbf24"
};

function MapBoundsUpdater({ targets, routers }) {
  const map = useMap();

  useEffect(() => {
    const allPoints = [
      ...targets.filter(t => t.latitude && t.longitude).map(t => [t.latitude, t.longitude]),
      ...routers.filter(r => r.latitude && r.longitude).map(r => [r.latitude, r.longitude])
    ];

    if (allPoints.length > 0) {
      const bounds = L.latLngBounds(allPoints);
      map.fitBounds(bounds, { padding: [50, 50] });
    }
  }, [map, targets, routers]);

  return null;
}

function createCustomIcon(type, status, controlled = false) {
  const statusColor = STATUS_COLORS[status] || STATUS_COLORS.unknown;
  const borderColor = controlled ? '#10b981' : statusColor;
  const borderWidth = controlled ? 3 : 2;

  const iconHtml = type === 'router' 
    ? `<svg width="40" height="40" viewBox="0 0 40 40" xmlns="http://www.w3.org/2000/svg">
         <circle cx="20" cy="20" r="18" fill="${statusColor}" stroke="${borderColor}" stroke-width="${borderWidth}"/>
         <path d="M15 20L18 17L21 20L18 23L15 20ZM25 20L22 17L19 20L22 23L25 20Z" fill="white"/>
         <circle cx="20" cy="20" r="3" fill="white"/>
       </svg>`
    : `<svg width="40" height="40" viewBox="0 0 40 40" xmlns="http://www.w3.org/2000/svg">
         <rect x="5" y="10" width="30" height="20" rx="2" fill="${statusColor}" stroke="${borderColor}" stroke-width="${borderWidth}"/>
         <rect x="10" y="15" width="8" height="5" fill="white" opacity="0.8"/>
         <rect x="22" y="15" width="8" height="5" fill="white" opacity="0.8"/>
         <rect x="10" y="22" width="20" height="3" fill="white" opacity="0.8"/>
       </svg>`;

  return L.divIcon({
    html: iconHtml,
    className: 'custom-map-marker',
    iconSize: [40, 40],
    iconAnchor: [20, 20],
    popupAnchor: [0, -20]
  });
}

export default function InfrastructureMap({ targets, generators, controlledGenerators, team }) {
  const [selectedSector, setSelectedSector] = useState('all');
  const [showConnections, setShowConnections] = useState(true);
  const [mapCenter] = useState([39.8283, -98.5795]); // Center of USA
  const [mapZoom] = useState(4);

  // Get all routers from targets' network connections
  const routers = []; // Would come from Router entity in real implementation

  const getTargetStatus = (target) => {
    if (!target.scored_services || target.scored_services.length === 0) {
      return 'unknown';
    }

    const services = target.scored_services.filter(s => s.is_scored);
    const greenCount = services.filter(s => s.current_status === 'green').length;
    const yellowCount = services.filter(s => s.current_status === 'yellow').length;
    const redCount = services.filter(s => s.current_status === 'red').length;

    const healthPercentage = (greenCount + (yellowCount * 0.5)) / services.length;

    if (healthPercentage >= 0.8) return 'green';
    if (healthPercentage >= 0.4) return 'yellow';
    return 'red';
  };

  const isControlledByTeam = (targetId) => {
    return controlledGenerators.some(g => g.target_id === targetId);
  };

  const getGeneratorForTarget = (targetId) => {
    return generators.find(g => g.target_id === targetId);
  };

  const filteredTargets = targets.filter(target => {
    if (!target.latitude || !target.longitude) return false;
    if (selectedSector === 'all') return true;
    return target.critical_infrastructure_sector === selectedSector;
  });

  const uniqueSectors = [...new Set(
    targets
      .filter(t => t.critical_infrastructure_sector)
      .map(t => t.critical_infrastructure_sector)
  )];

  // Calculate network connections
  const connections = [];
  filteredTargets.forEach(target => {
    if (target.network_connections) {
      target.network_connections.forEach(conn => {
        const connectedTarget = targets.find(t => t.id === conn.to_node_id);
        if (connectedTarget && connectedTarget.latitude && connectedTarget.longitude) {
          connections.push({
            from: [target.latitude, target.longitude],
            to: [connectedTarget.latitude, connectedTarget.longitude],
            status: conn.status || 'active',
            bandwidth: conn.bandwidth_mbps
          });
        }
      });
    }
  });

  return (
    <div className="space-y-4">
      {/* Map Controls */}
      <Card className="bg-gray-900/50 border-green-500/20">
        <CardContent className="p-4">
          <div className="flex flex-wrap gap-4 items-center justify-between">
            <div className="flex gap-4 items-center">
              <div>
                <label className="text-xs text-gray-400 mb-1 block">Filter by Sector</label>
                <Select value={selectedSector} onValueChange={setSelectedSector}>
                  <SelectTrigger className="w-48 bg-gray-800 border-green-500/20 text-gray-200">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="bg-gray-800 border-green-500/20">
                    <SelectItem value="all" className="text-gray-200">All Sectors</SelectItem>
                    {uniqueSectors.map(sector => (
                      <SelectItem key={sector} value={sector} className="text-gray-200">
                        {sector}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              <div className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={showConnections}
                  onChange={(e) => setShowConnections(e.target.checked)}
                  className="rounded"
                  id="show-connections"
                />
                <label htmlFor="show-connections" className="text-sm text-gray-300 cursor-pointer">
                  Show Network Connections
                </label>
              </div>
            </div>

            {/* Legend */}
            <div className="flex gap-6 text-xs">
              <div className="flex items-center gap-1">
                <div className="w-3 h-3 rounded-full bg-green-500"></div>
                <span className="text-gray-400">Healthy</span>
              </div>
              <div className="flex items-center gap-1">
                <div className="w-3 h-3 rounded-full bg-yellow-500"></div>
                <span className="text-gray-400">Degraded</span>
              </div>
              <div className="flex items-center gap-1">
                <div className="w-3 h-3 rounded-full bg-red-500"></div>
                <span className="text-gray-400">Critical</span>
              </div>
              <div className="flex items-center gap-1">
                <div className="w-3 h-3 rounded-full bg-green-500 ring-2 ring-green-500"></div>
                <span className="text-gray-400">Controlled</span>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Map */}
      <Card className="bg-gray-900/50 border-green-500/20">
        <CardContent className="p-0">
          <div style={{ height: '600px', width: '100%' }} className="rounded-lg overflow-hidden">
            <MapContainer
              center={mapCenter}
              zoom={mapZoom}
              style={{ height: '100%', width: '100%' }}
              className="z-0"
            >
              <TileLayer
                url="https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png"
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions">CARTO</a>'
              />

              <MapBoundsUpdater targets={filteredTargets} routers={routers} />

              {/* Draw network connections */}
              {showConnections && connections.map((conn, index) => {
                const lineColor = STATUS_COLORS[conn.status] || STATUS_COLORS.unknown;
                return (
                  <Polyline
                    key={`connection-${index}`}
                    positions={[conn.from, conn.to]}
                    pathOptions={{
                      color: lineColor,
                      weight: 2,
                      opacity: 0.6,
                      dashArray: conn.status === 'active' ? null : '5, 10'
                    }}
                  />
                );
              })}

              {/* Draw sector circles (representing infrastructure zones) */}
              {selectedSector !== 'all' && filteredTargets.length > 0 && (
                filteredTargets.map((target, index) => {
                  const sectorColor = SECTOR_COLORS[target.critical_infrastructure_sector] || '#6b7280';
                  return (
                    <Circle
                      key={`sector-${index}`}
                      center={[target.latitude, target.longitude]}
                      radius={50000} // 50km radius
                      pathOptions={{
                        fillColor: sectorColor,
                        fillOpacity: 0.1,
                        color: sectorColor,
                        weight: 1,
                        opacity: 0.3
                      }}
                    />
                  );
                })
              )}

              {/* Draw target markers */}
              {filteredTargets.map((target) => {
                const status = getTargetStatus(target);
                const controlled = isControlledByTeam(target.id);
                const generator = getGeneratorForTarget(target.id);

                return (
                  <Marker
                    key={target.id}
                    position={[target.latitude, target.longitude]}
                    icon={createCustomIcon('target', status, controlled)}
                  >
                    <Popup className="custom-popup">
                      <div className="min-w-[280px] p-2">
                        <div className="flex items-start justify-between mb-3">
                          <div>
                            <h3 className="font-bold text-lg text-gray-900">{target.name}</h3>
                            <p className="text-sm text-gray-600">{target.description}</p>
                          </div>
                          <Server className="w-5 h-5 text-gray-600" />
                        </div>

                        <div className="space-y-2">
                          {target.critical_infrastructure_sector && (
                            <div>
                              <p className="text-xs text-gray-500 font-semibold">Critical Infrastructure</p>
                              <Badge 
                                style={{ 
                                  backgroundColor: SECTOR_COLORS[target.critical_infrastructure_sector] + '20',
                                  color: SECTOR_COLORS[target.critical_infrastructure_sector],
                                  borderColor: SECTOR_COLORS[target.critical_infrastructure_sector] + '40'
                                }}
                                className="border"
                              >
                                {target.critical_infrastructure_sector}
                              </Badge>
                            </div>
                          )}

                          <div>
                            <p className="text-xs text-gray-500 font-semibold mb-1">System Status</p>
                            <div className="flex items-center gap-2">
                              {status === 'green' && <CheckCircle className="w-4 h-4 text-green-600" />}
                              {status === 'yellow' && <AlertTriangle className="w-4 h-4 text-yellow-600" />}
                              {status === 'red' && <AlertTriangle className="w-4 h-4 text-red-600" />}
                              {status === 'unknown' && <AlertTriangle className="w-4 h-4 text-gray-600" />}
                              <span className="text-sm capitalize font-medium">{status}</span>
                            </div>
                          </div>

                          {target.scored_services && target.scored_services.length > 0 && (
                            <div>
                              <p className="text-xs text-gray-500 font-semibold mb-1">Services</p>
                              <div className="flex flex-wrap gap-1">
                                {target.scored_services.slice(0, 4).map((service, idx) => (
                                  <Badge 
                                    key={idx} 
                                    variant="outline"
                                    className="text-xs"
                                    style={{
                                      borderColor: STATUS_COLORS[service.current_status],
                                      color: STATUS_COLORS[service.current_status]
                                    }}
                                  >
                                    {service.name}:{service.port}
                                  </Badge>
                                ))}
                                {target.scored_services.length > 4 && (
                                  <span className="text-xs text-gray-500">
                                    +{target.scored_services.length - 4} more
                                  </span>
                                )}
                              </div>
                            </div>
                          )}

                          {controlled && generator && (
                            <div className="pt-2 border-t border-gray-200">
                              <div className="flex items-center justify-between">
                                <div className="flex items-center gap-2">
                                  <Shield className="w-4 h-4 text-green-600" />
                                  <span className="text-sm font-semibold text-green-600">
                                    Controlled by {team?.name || 'Your Team'}
                                  </span>
                                </div>
                              </div>
                              <div className="mt-2 text-xs text-gray-600">
                                <p>Generating: {generator.current_rate?.toFixed(1) || 0} units/hr</p>
                                <p>Efficiency: {((generator.efficiency_multiplier || 1) * 100).toFixed(0)}%</p>
                              </div>
                            </div>
                          )}

                          {target.ip_address && (
                            <div className="pt-2 border-t border-gray-200">
                              <p className="text-xs text-gray-500">IP: {target.ip_address}</p>
                            </div>
                          )}
                        </div>
                      </div>
                    </Popup>
                  </Marker>
                );
              })}

              {/* Draw router markers */}
              {routers.map((router) => (
                <Marker
                  key={router.id}
                  position={[router.latitude, router.longitude]}
                  icon={createCustomIcon('router', router.status, false)}
                >
                  <Popup>
                    <div className="min-w-[250px] p-2">
                      <div className="flex items-start justify-between mb-2">
                        <div>
                          <h3 className="font-bold text-gray-900">{router.name}</h3>
                          <p className="text-xs text-gray-600">{router.model}</p>
                        </div>
                        <Radio className="w-5 h-5 text-gray-600" />
                      </div>

                      <div className="space-y-1 text-sm">
                        <div className="flex justify-between">
                          <span className="text-gray-600">Status:</span>
                          <span className="font-medium capitalize">{router.status}</span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-gray-600">IP:</span>
                          <span className="font-mono text-xs">{router.ip_address}</span>
                        </div>
                        {router.vendor && (
                          <div className="flex justify-between">
                            <span className="text-gray-600">Vendor:</span>
                            <span>{router.vendor}</span>
                          </div>
                        )}
                      </div>
                    </div>
                  </Popup>
                </Marker>
              ))}
            </MapContainer>
          </div>
        </CardContent>
      </Card>

      {/* Statistics Panel */}
      <div className="grid md:grid-cols-4 gap-4">
        <Card className="bg-gray-900/50 border-green-500/20">
          <CardContent className="p-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-xs text-gray-400">Total Targets</p>
                <p className="text-2xl font-bold text-gray-200">{filteredTargets.length}</p>
              </div>
              <Server className="w-8 h-8 text-gray-600" />
            </div>
          </CardContent>
        </Card>

        <Card className="bg-gray-900/50 border-green-500/20">
          <CardContent className="p-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-xs text-gray-400">Controlled</p>
                <p className="text-2xl font-bold text-green-400">
                  {filteredTargets.filter(t => isControlledByTeam(t.id)).length}
                </p>
              </div>
              <Shield className="w-8 h-8 text-green-400 opacity-50" />
            </div>
          </CardContent>
        </Card>

        <Card className="bg-gray-900/50 border-green-500/20">
          <CardContent className="p-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-xs text-gray-400">Healthy</p>
                <p className="text-2xl font-bold text-green-400">
                  {filteredTargets.filter(t => getTargetStatus(t) === 'green').length}
                </p>
              </div>
              <CheckCircle className="w-8 h-8 text-green-400 opacity-50" />
            </div>
          </CardContent>
        </Card>

        <Card className="bg-gray-900/50 border-green-500/20">
          <CardContent className="p-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-xs text-gray-400">Critical</p>
                <p className="text-2xl font-bold text-red-400">
                  {filteredTargets.filter(t => getTargetStatus(t) === 'red').length}
                </p>
              </div>
              <AlertTriangle className="w-8 h-8 text-red-400 opacity-50" />
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Sector Breakdown */}
      {selectedSector === 'all' && uniqueSectors.length > 0 && (
        <Card className="bg-gray-900/50 border-green-500/20">
          <CardHeader>
            <CardTitle className="text-green-400">Infrastructure Sectors</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-3">
              {uniqueSectors.map(sector => {
                const sectorTargets = targets.filter(t => t.critical_infrastructure_sector === sector);
                const controlled = sectorTargets.filter(t => isControlledByTeam(t.id)).length;
                const sectorColor = SECTOR_COLORS[sector] || '#6b7280';

                return (
                  <div 
                    key={sector}
                    className="p-3 rounded-lg border cursor-pointer hover:bg-gray-800/50 transition-colors"
                    style={{ borderColor: sectorColor + '40' }}
                    onClick={() => setSelectedSector(sector)}
                  >
                    <div className="flex items-start justify-between mb-2">
                      <p className="text-sm font-semibold text-gray-200">{sector}</p>
                      <div 
                        className="w-3 h-3 rounded-full"
                        style={{ backgroundColor: sectorColor }}
                      ></div>
                    </div>
                    <div className="flex items-center justify-between text-xs">
                      <span className="text-gray-400">{sectorTargets.length} targets</span>
                      {controlled > 0 && (
                        <Badge className="bg-green-500/20 text-green-400 text-xs">
                          {controlled} controlled
                        </Badge>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}