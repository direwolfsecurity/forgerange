import React from 'react';
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Target as TargetIcon, Trash2, Power, PowerOff, Edit, ExternalLink, Shield, MapPin } from "lucide-react";
import { motion } from "framer-motion";

export default function TargetsList({ targets, servers, challenges, onDelete, onEdit }) {
  const getServerName = (serverId) => {
    const server = servers.find(s => s.id === serverId);
    return server ? server.name : 'Unknown Server';
  };

  const getChallengeName = (challengeId) => {
    if (!challengeId) return null;
    const challenge = challenges.find(c => c.id === challengeId);
    return challenge ? challenge.name : 'Unknown Challenge';
  };

  const getDifficultyColor = (difficulty) => {
    switch(difficulty) {
      case 'critical': return 'bg-red-500/20 text-red-400 border-red-500/30';
      case 'hard': return 'bg-orange-500/20 text-orange-400 border-orange-500/30';
      case 'medium': return 'bg-yellow-500/20 text-yellow-400 border-yellow-500/30';
      default: return 'bg-green-500/20 text-green-400 border-green-500/30';
    }
  };

  return (
    <Card className="bg-gray-900/50 border-green-500/20">
      <CardHeader className="border-b border-green-500/10">
        <CardTitle className="text-green-400 flex items-center gap-2">
          <TargetIcon className="w-5 h-5" />
          Active Targets ({targets.length})
        </CardTitle>
      </CardHeader>
      <CardContent className="p-6">
        {targets.length === 0 ? (
          <div className="text-center py-8">
            <TargetIcon className="w-12 h-12 mx-auto mb-4 text-gray-600" />
            <p className="text-gray-500">No targets added yet</p>
          </div>
        ) : (
          <div className="space-y-4">
            {targets.map((target, index) => (
              <motion.div
                key={target.id}
                initial={{ opacity: 0, x: -20 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: index * 0.05 }}
                className="p-4 bg-gray-800/50 rounded-lg border border-green-500/10 hover:border-green-500/20 transition-all"
              >
                <div className="flex items-start justify-between mb-3">
                  <div className="flex-1">
                    <div className="flex items-center gap-3 mb-2">
                      <h3 className="font-bold text-gray-200 text-lg">{target.name}</h3>
                      <Badge className={
                        target.status === 'running' 
                          ? "bg-green-500/20 text-green-400 border-green-500/30" 
                          : target.status === 'stopped'
                          ? "bg-red-500/20 text-red-400 border-red-500/30"
                          : "bg-gray-500/20 text-gray-400 border-gray-500/30"
                      }>
                        {target.status === 'running' ? (
                          <Power className="w-3 h-3 mr-1" />
                        ) : (
                          <PowerOff className="w-3 h-3 mr-1" />
                        )}
                        {target.status}
                      </Badge>
                      <Badge variant="outline" className="text-xs">
                        VM {target.vm_id}
                      </Badge>
                      {target.difficulty && (
                        <Badge className={getDifficultyColor(target.difficulty)}>
                          {target.difficulty}
                        </Badge>
                      )}
                    </div>

                    {target.description && (
                      <p className="text-sm text-gray-400 mb-3">{target.description}</p>
                    )}

                    <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm">
                      <div className="space-y-1">
                        <p className="text-gray-500 text-xs">Server</p>
                        <p className="text-gray-300">📡 {getServerName(target.proxmox_server_id)}</p>
                      </div>
                      {target.ip_address && (
                        <div className="space-y-1">
                          <p className="text-gray-500 text-xs">IP Address</p>
                          <p className="text-gray-300">🌐 {target.ip_address}</p>
                        </div>
                      )}
                      {target.os_type && (
                        <div className="space-y-1">
                          <p className="text-gray-500 text-xs">Operating System</p>
                          <p className="text-gray-300">🖥️ {target.os_type} {target.os_version}</p>
                        </div>
                      )}
                      {target.cvss_score !== undefined && (
                        <div className="space-y-1">
                          <p className="text-gray-500 text-xs">CVSS Score</p>
                          <p className="text-gray-300">
                            <Shield className="w-3 h-3 inline mr-1" />
                            {target.cvss_score.toFixed(1)}/10
                          </p>
                        </div>
                      )}
                    </div>

                    {target.critical_infrastructure_sector && (
                      <div className="mt-3">
                        <p className="text-xs text-gray-500 mb-2">Critical Infra. Sector:</p>
                        <Badge className="bg-purple-500/20 text-purple-400 border-purple-500/30">
                          {target.critical_infrastructure_sector}
                        </Badge>
                      </div>
                    )}

                    {target.latitude && target.longitude && (
                      <div className="mt-3">
                        <p className="text-xs text-gray-500 mb-2">Location:</p>
                        <Badge className="bg-cyan-500/20 text-cyan-400 border-cyan-500/30">
                          <MapPin className="w-3 h-3 mr-1" />
                          Lat: {target.latitude}, Long: {target.longitude}
                        </Badge>
                      </div>
                    )}

                    {target.scored_services && target.scored_services.length > 0 && (
                      <div className="mt-3">
                        <p className="text-xs text-gray-500 mb-2">Scored Services:</p>
                        <div className="flex flex-wrap gap-2">
                          {target.scored_services.map((service, idx) => (
                            <Badge 
                              key={idx} 
                              variant="outline" 
                              className={
                                `text-xs border-blue-500/30 ${
                                  service.current_status === 'green' ? 'bg-green-500/10 text-green-400' :
                                  service.current_status === 'yellow' ? 'bg-yellow-500/10 text-yellow-400' :
                                  service.current_status === 'red' ? 'bg-red-500/10 text-red-400' :
                                  'bg-blue-500/10 text-blue-400'
                                }`
                              }
                            >
                              {service.name}:{service.port}/{service.protocol} ({service.points}pts) - {service.current_status}
                            </Badge>
                          ))}
                        </div>
                      </div>
                    )}

                    {target.cve_links && target.cve_links.length > 0 && (
                      <div className="mt-3">
                        <p className="text-xs text-gray-500 mb-2">CVE References:</p>
                        <div className="flex flex-wrap gap-2">
                          {target.cve_links.slice(0, 3).map((cve, idx) => (
                            <a
                              key={idx}
                              href={cve}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="text-xs text-cyan-400 hover:text-cyan-300 flex items-center gap-1"
                            >
                              <ExternalLink className="w-3 h-3" />
                              CVE Link
                            </a>
                          ))}
                          {target.cve_links.length > 3 && (
                            <span className="text-xs text-gray-500">+{target.cve_links.length - 3} more</span>
                          )}
                        </div>
                      </div>
                    )}

                    {target.challenge_id && (
                      <div className="mt-3">
                        <Badge className="bg-purple-500/20 text-purple-400 border-purple-500/30">
                          🎯 {getChallengeName(target.challenge_id)}
                        </Badge>
                      </div>
                    )}

                    {!target.challenge_id && (
                      <p className="text-xs text-yellow-500 mt-3">⚠️ Not assigned to any challenge</p>
                    )}
                  </div>

                  <div className="flex gap-2">
                    <Button
                      variant="outline"
                      size="icon"
                      onClick={() => onEdit(target)}
                      className="border-blue-500/30 text-blue-400 hover:bg-blue-500/10"
                    >
                      <Edit className="w-4 h-4" />
                    </Button>
                    <Button
                      variant="outline"
                      size="icon"
                      onClick={() => onDelete(target.id)}
                      className="border-red-500/30 text-red-400 hover:bg-red-500/10"
                    >
                      <Trash2 className="w-4 h-4" />
                    </Button>
                  </div>
                </div>
              </motion.div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}