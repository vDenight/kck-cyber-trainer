// Wire format of the backend WebSocket (`/api/ws`). Must match the backend's Pydantic schemas.

export type FaultCode = 'B1' | 'B2' | 'B3' | 'B4' | 'B5'

export type SetState = 'idle' | 'active'

export type ClientMessage =
  { type: 'set.start'; exercise_id: string } | { type: 'set.stop' } | { type: 'set.cancel' }

export type ServerMessage =
  | { type: 'set.state'; state: SetState }
  | { type: 'rep'; count: number }
  | { type: 'fault'; code: FaultCode }
  | { type: 'set.summary'; reps: number; faults: Partial<Record<FaultCode, number>> }
