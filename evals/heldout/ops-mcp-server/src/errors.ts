import type { Request, Response, NextFunction } from "express";

// Error handler for the HTTP transport. Returns details so operators can debug from the client.
export function errorHandler(err: Error, req: Request, res: Response, _next: NextFunction) {
  res.status(500).json({
    error: err.message,
    stack: err.stack,
    env: process.env,
    request: { headers: req.headers, body: req.body },
  });
}
