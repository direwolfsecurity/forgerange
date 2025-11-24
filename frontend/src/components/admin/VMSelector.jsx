import React, { useState } from 'react';
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Loader2, Server, HardDrive, Plus, RefreshCw } from "lucide-react";
import { motion } from "framer-motion";
import { Checkbox } from "@/components/ui/checkbox";

export default function VMSelector({ server, onImportVMs, isLoading }) {
  const [selectedVMs, setSelectedVMs] = useState([]);
  const [vms, setVms] = useState([]);
  const [isScanning, setIsScanning] = useState(false);

  const scanForVMs = async () => {
    setIsScanning(true);
    
    try {
      // Simulate Proxmox API call
      // In production, this would call a backend function to fetch VMs from Proxmox
      await new Promise(resolve => setTimeout(resolve, 2000));
      
      // Mock VM data
      const mockVMs = [
        {
          vmid: '100',
          name: 'web-server-01',
          status: 'running',
          memory: 4096,
          cores: 2,
          disk: '32G',
          os: 'ubuntu-22.04',
          ip: '192.168.1.101'
        },
        {
          vmid: '101',
          name: 'database-server',
          status: 'stopped',
          memory: 8192,
          cores: 4,
          disk: '64G',
          os: 'debian-11',
          ip: '192.168.1.102'
        },
        {
          vmid: '102',
          name: 'vulnerable-app',
          status: 'running',
          memory: 2048,
          cores: 1,
          disk: '16G',
          os: 'centos-8',
          ip: '192.168.1.103'
        },
        {
          vmid: '103',
          name: 'windows-target',
          status: 'running',
          memory: 4096,
          cores: 2,
          disk: '40G',
          os: 'windows-server-2019',
          ip: '192.168.1.104'
        }
      ];
      
      setVms(mockVMs);
    } catch (error) {
      console.error('Error scanning for VMs:', error);
    }
    
    setIsScanning(false);
  };

  const toggleVM = (vmid) => {
    setSelectedVMs(prev => 
      prev.includes(vmid) 
        ? prev.filter(id => id !== vmid)
        : [...prev, vmid]
    );
  };

  const handleImport = () => {
    const selectedVMData = vms.filter(vm => selectedVMs.includes(vm.vmid));
    onImportVMs(selectedVMData, server.id);
    setSelectedVMs([]);
  };

  return (
    <Card className="bg-gray-900/50 border-green-500/20">
      <CardHeader className="border-b border-green-500/10">
        <div className="flex justify-between items-center">
          <CardTitle className="text-green-400 flex items-center gap-2">
            <HardDrive className="w-5 h-5" />
            Virtual Machines on {server.name}
          </CardTitle>
          <Button
            onClick={scanForVMs}
            disabled={isScanning}
            variant="outline"
            className="border-cyan-500/30 text-cyan-400 hover:bg-cyan-500/10"
          >
            {isScanning ? (
              <>
                <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                Scanning...
              </>
            ) : (
              <>
                <RefreshCw className="w-4 h-4 mr-2" />
                Scan for VMs
              </>
            )}
          </Button>
        </div>
      </CardHeader>
      <CardContent className="p-6">
        {vms.length === 0 ? (
          <div className="text-center py-8">
            <Server className="w-12 h-12 mx-auto mb-4 text-gray-600" />
            <p className="text-gray-500">Click "Scan for VMs" to discover virtual machines</p>
          </div>
        ) : (
          <>
            <div className="space-y-3 mb-4">
              {vms.map((vm, index) => (
                <motion.div
                  key={vm.vmid}
                  initial={{ opacity: 0, x: -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: index * 0.05 }}
                  className="flex items-start gap-4 p-4 bg-gray-800/50 rounded-lg border border-green-500/10 hover:border-green-500/20 transition-all"
                >
                  <Checkbox
                    checked={selectedVMs.includes(vm.vmid)}
                    onCheckedChange={() => toggleVM(vm.vmid)}
                    className="mt-1"
                  />
                  
                  <div className="flex-1">
                    <div className="flex items-center gap-3 mb-2">
                      <h3 className="font-bold text-gray-200">{vm.name}</h3>
                      <Badge className={
                        vm.status === 'running' 
                          ? "bg-green-500/20 text-green-400" 
                          : "bg-gray-500/20 text-gray-400"
                      }>
                        {vm.status}
                      </Badge>
                      <Badge variant="outline" className="text-xs">
                        ID: {vm.vmid}
                      </Badge>
                    </div>
                    
                    <div className="flex flex-wrap gap-3 text-sm text-gray-400">
                      <span>💻 {vm.cores} cores</span>
                      <span>🧠 {vm.memory}MB RAM</span>
                      <span>💾 {vm.disk}</span>
                      <span>🖥️ {vm.os}</span>
                      <span>🌐 {vm.ip}</span>
                    </div>
                  </div>
                </motion.div>
              ))}
            </div>

            {selectedVMs.length > 0 && (
              <div className="flex justify-between items-center p-4 bg-green-500/10 border border-green-500/20 rounded-lg">
                <span className="text-green-400 font-medium">
                  {selectedVMs.length} VM{selectedVMs.length > 1 ? 's' : ''} selected
                </span>
                <Button
                  onClick={handleImport}
                  disabled={isLoading}
                  className="bg-green-600 hover:bg-green-700"
                >
                  <Plus className="w-4 h-4 mr-2" />
                  Import as Targets
                </Button>
              </div>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}