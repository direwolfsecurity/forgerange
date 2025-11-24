import React, { useState } from 'react';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Flag, Lightbulb, Loader2, CheckCircle, XCircle } from "lucide-react";
import { motion, AnimatePresence } from "framer-motion";

const categoryColors = {
  web: "bg-blue-500/20 text-blue-400 border-blue-500/30",
  crypto: "bg-purple-500/20 text-purple-400 border-purple-500/30",
  forensics: "bg-green-500/20 text-green-400 border-green-500/30",
  pwn: "bg-red-500/20 text-red-400 border-red-500/30",
  reverse: "bg-yellow-500/20 text-yellow-400 border-yellow-500/30",
  misc: "bg-gray-500/20 text-gray-400 border-gray-500/30"
};

export default function ChallengeModal({ challenge, isOpen, onClose, onSubmit, isSubmitting, submitResult, isSolved }) {
  const [flag, setFlag] = useState('');
  const [showHints, setShowHints] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!flag.trim()) return;
    await onSubmit(flag);
    if (submitResult?.correct) {
      setFlag('');
    }
  };

  return (
    <Dialog open={isOpen} onOpenChange={onClose}>
      <DialogContent className="bg-gray-900 border-green-500/20 text-gray-200 max-w-2xl">
        <DialogHeader>
          <DialogTitle className="text-2xl text-green-400 flex items-center gap-2">
            <Flag className="w-6 h-6" />
            {challenge?.name}
          </DialogTitle>
        </DialogHeader>
        
        <div className="space-y-6">
          {/* Challenge Info */}
          <div className="flex gap-2">
            <Badge className={categoryColors[challenge?.category] || categoryColors.misc}>
              {challenge?.category}
            </Badge>
            <Badge className="bg-gray-800 text-gray-300">
              {challenge?.points} points
            </Badge>
            <Badge className="bg-gray-800 text-gray-300">
              {challenge?.solves || 0} solves
            </Badge>
            {isSolved && (
              <Badge className="bg-green-500/20 text-green-400 border-green-500/30">
                Already Solved
              </Badge>
            )}
          </div>

          {/* Description */}
          <div className="bg-gray-800/50 rounded-lg p-4 border border-green-500/10">
            <p className="text-gray-300 whitespace-pre-wrap">{challenge?.description}</p>
          </div>

          {/* Hints */}
          {challenge?.hints && challenge.hints.length > 0 && (
            <div>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setShowHints(!showHints)}
                className="mb-3 text-cyan-400 border-cyan-500/30 hover:bg-cyan-500/10"
              >
                <Lightbulb className="w-4 h-4 mr-2" />
                {showHints ? 'Hide' : 'Show'} Hints ({challenge.hints.length})
              </Button>
              <AnimatePresence>
                {showHints && (
                  <motion.div
                    initial={{ opacity: 0, height: 0 }}
                    animate={{ opacity: 1, height: 'auto' }}
                    exit={{ opacity: 0, height: 0 }}
                    className="space-y-2"
                  >
                    {challenge.hints.map((hint, index) => (
                      <div key={index} className="bg-cyan-500/5 border border-cyan-500/20 rounded-lg p-3">
                        <p className="text-sm text-cyan-300">💡 {hint}</p>
                      </div>
                    ))}
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          )}

          {/* Submit Result */}
          <AnimatePresence>
            {submitResult && (
              <motion.div
                initial={{ opacity: 0, y: -10 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -10 }}
              >
                <Alert className={submitResult.correct 
                  ? "bg-green-500/10 border-green-500/30" 
                  : "bg-red-500/10 border-red-500/30"
                }>
                  {submitResult.correct ? (
                    <CheckCircle className="h-4 w-4 text-green-400" />
                  ) : (
                    <XCircle className="h-4 w-4 text-red-400" />
                  )}
                  <AlertDescription className={submitResult.correct ? "text-green-400" : "text-red-400"}>
                    {submitResult.message}
                  </AlertDescription>
                </Alert>
              </motion.div>
            )}
          </AnimatePresence>

          {/* Flag Submission */}
          {!isSolved && (
            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <Input
                  placeholder="flag{enter_your_flag_here}"
                  value={flag}
                  onChange={(e) => setFlag(e.target.value)}
                  className="bg-gray-800 border-green-500/20 text-gray-200 placeholder:text-gray-500 focus:border-green-500"
                  disabled={isSubmitting}
                />
              </div>
              <Button 
                type="submit" 
                className="w-full bg-green-600 hover:bg-green-700 text-white"
                disabled={isSubmitting || !flag.trim()}
              >
                {isSubmitting ? (
                  <>
                    <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                    Submitting...
                  </>
                ) : (
                  <>
                    <Flag className="w-4 h-4 mr-2" />
                    Submit Flag
                  </>
                )}
              </Button>
            </form>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}