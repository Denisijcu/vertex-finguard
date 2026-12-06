import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import { ComplaintListResponse, TriageResponse } from '../models/finguard.model';

@Injectable({ providedIn: 'root' })
export class FinGuardService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = 'http://127.0.0.1:8002/api/v1';

  getComplaints(q = '', timely = 'ALL', state = '', limit = 25): Observable<ComplaintListResponse> {
    let params = new HttpParams()
      .set('timely', timely)
      .set('limit', limit.toString());

    if (q.trim()) {
      params = params.set('q', q.trim());
    }
    if (state.trim()) {
      params = params.set('state', state.trim().toUpperCase());
    }
    return this.http.get<ComplaintListResponse>(`${this.baseUrl}/complaints`, { params });
  }

  runTriage(complaintId: string): Observable<TriageResponse> {
    return this.http.post<TriageResponse>(`${this.baseUrl}/triage`, { complaint_id: complaintId });
  }
}