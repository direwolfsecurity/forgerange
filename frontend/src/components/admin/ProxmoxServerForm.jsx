import React, { useState } from 'react';
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Server, Loader2, CheckCircle, XCircle } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";

export default function ProxmoxServerForm({ onSubmit, onCancel, editingServer, isProcessing }) {
  const [formData, setFormData] = useState(editingServer || {
    name: '',
    ip_address: '',
    port: 8006,
    username: 'root@pam',
    password: '',
    realm: 'pam'
  });

  const [testResult, setTestResult] = useState(null);
  const [isTesting, setIsTesting] = useState(false);

  const handleSubmit = (e) => {
    e.preventDefault();
    onSubmit(formData);
  };

  const testConnection = async () => {
    setIsTesting(true);
    setTestResult(null);
    
    try {
      // Simulate connection test
      // In production, this would call a backend function to test Proxmox API
      await new Promise(resolve => setTimeout(resolve, 2000));
      
      // For now, we'll just validate the format
      if (formData.ip_address && formData.username && formData.password) {
        setTestResult({
          success: true,
          message: 'Connection parameters look valid. Save to connect to server.'
        });
      } else {
        setTestResult({
          success: false,
          message: 'Please fill in all required fields.'
        });
      }
    } catch (error) {
      setTestResult({
        success: false,
        message: 'Connection test failed. Please check your credentials.'
      });
    }
    
    setIsTesting(false);
  };

  return (
    <Card className="bg-gray-900/50 border-green-500/20">
      <CardHeader className="border-b border-green-500/10">
        <CardTitle className="text-green-400 flex items-center gap-2">
          <Server className="w-5 h-5" />
          {editingServer ? 'Edit' : 'Add'} Proxmox Server
        </CardTitle>
      </CardHeader>
      <CardContent className="p-6">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <Label htmlFor="name" className="text-gray-300">Server Name *</Label>
            <Input
              id="name"
              value={formData.name}
              onChange={(e) => setFormData({...formData, name: e.target.value})}
              className="bg-gray-800 border-green-500/20 text-gray-200"
              placeholder="Production Hypervisor 1"
              required
            />
          </div>

          <div className="grid md:grid-cols-2 gap-4">
            <div>
              <Label htmlFor="ip_address" className="text-gray-300">IP Address / Hostname *</Label>
              <Input
                id="ip_address"
                value={formData.ip_address}
                onChange={(e) => setFormData({...formData, ip_address: e.target.value})}
                className="bg-gray-800 border-green-500/20 text-gray-200"
                placeholder="192.168.1.100"
                required
              />
            </div>

            <div>
              <Label htmlFor="port" className="text-gray-300">Port</Label>
              <Input
                id="port"
                type="number"
                value={formData.port}
                onChange={(e) => setFormData({...formData, port: parseInt(e.target.value)})}
                className="bg-gray-800 border-green-500/20 text-gray-200"
                placeholder="8006"
              />
            </div>
          </div>

          <div className="grid md:grid-cols-2 gap-4">
            <div>
              <Label htmlFor="username" className="text-gray-300">Username *</Label>
              <Input
                id="username"
                value={formData.username}
                onChange={(e) => setFormData({...formData, username: e.target.value})}
                className="bg-gray-800 border-green-500/20 text-gray-200"
                placeholder="root@pam"
                required
              />
              <p className="text-xs text-gray-500 mt-1">Format: username@realm</p>
            </div>

            <div>
              <Label htmlFor="password" className="text-gray-300">Password *</Label>
              <Input
                id="password"
                type="password"
                value={formData.password}
                onChange={(e) => setFormData({...formData, password: e.target.value})}
                className="bg-gray-800 border-green-500/20 text-gray-200"
                required
              />
            </div>
          </div>

          {testResult && (
            <Alert className={testResult.success 
              ? "bg-green-500/10 border-green-500/30" 
              : "bg-red-500/10 border-red-500/30"
            }>
              {testResult.success ? (
                <CheckCircle className="h-4 w-4 text-green-400" />
              ) : (
                <XCircle className="h-4 w-4 text-red-400" />
              )}
              <AlertDescription className={testResult.success ? "text-green-400" : "text-red-400"}>
                {testResult.message}
              </AlertDescription>
            </Alert>
          )}

          <div className="flex gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={testConnection}
              disabled={isTesting}
              className="border-cyan-500/30 text-cyan-400 hover:bg-cyan-500/10"
            >
              {isTesting ? (
                <>
                  <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                  Testing...
                </>
              ) : (
                'Test Connection'
              )}
            </Button>
            
            <div className="flex-1"></div>
            
            <Button
              type="button"
              variant="outline"
              onClick={onCancel}
              className="border-gray-600"
            >
              Cancel
            </Button>
            
            <Button
              type="submit"
              className="bg-green-600 hover:bg-green-700"
              disabled={isProcessing}
            >
              {editingServer ? 'Update' : 'Add'} Server
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}