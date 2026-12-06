import { Component, OnInit, inject, signal, computed } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';

import { MatToolbarModule } from '@angular/material/toolbar';
import { MatSidenavModule } from '@angular/material/sidenav';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatDividerModule } from '@angular/material/divider';
import { MatTooltipModule } from '@angular/material/tooltip';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { MatExpansionModule } from '@angular/material/expansion';

import { FinGuardService } from './services/finguard.service';
import { ComplaintItem, TriageResponse } from './models/finguard.model';
import { Lang, TRANSLATIONS } from './i18n/translations';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    MatToolbarModule,
    MatSidenavModule,
    MatCardModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
    MatButtonModule,
    MatIconModule,
    MatProgressBarModule,
    MatDividerModule,
    MatTooltipModule,
    MatSnackBarModule,
    MatExpansionModule,
  ],
  templateUrl: './app.html',
  styleUrl: './app.scss',
})
export class App implements OnInit {
  private readonly service = inject(FinGuardService);
  private readonly snackBar = inject(MatSnackBar);

  lang = signal<Lang>('es');
  t = computed(() => TRANSLATIONS[this.lang()]);

  query = signal('');
  timely = signal('ALL');
  stateCode = signal('');
  limit = signal(25);

  complaints = signal<ComplaintItem[]>([]);
  loadingList = signal(false);
  loadingTriage = signal(false);
  selectedComplaintId = signal<string | null>(null);
  triageResult = signal<TriageResponse | null>(null);
  errorMsg = signal<string | null>(null);
  guideOpen = signal(false);

  totalCount = computed(() => this.complaints().length);
  untimelyCount = computed(() =>
    this.complaints().filter((c) => c.timely.toLowerCase() === 'no').length
  );
  entityCount = computed(() => new Set(this.complaints().map((c) => c.company)).size);
  fraudSignalCount = computed(() =>
    this.complaints().filter((c) =>
      /(fraud|unauthorized|identity theft|scam|frozen|locked)/i.test(`${c.issue} ${c.narrative}`)
    ).length
  );

  ngOnInit(): void {
    this.loadComplaints();
  }

  toggleLang(): void {
    this.lang.update((c) => (c === 'es' ? 'en' : 'es'));
  }

  loadComplaints(): void {
    this.loadingList.set(true);
    this.errorMsg.set(null);

    this.service.getComplaints(this.query(), this.timely(), this.stateCode(), this.limit()).subscribe({
      next: (res) => {
        this.complaints.set(res.items);
        this.loadingList.set(false);
      },
      error: () => {
        this.errorMsg.set(this.t().errApi);
        this.loadingList.set(false);
      },
    });
  }

  applyPreset(preset: 'untimely' | 'fcra' | 'fdcpa' | 'fraud' | 'fl' | 'reset'): void {
    if (preset === 'reset') {
      this.query.set('');
      this.timely.set('ALL');
      this.stateCode.set('');
      this.notify(this.t().toastReset);
    } else if (preset === 'untimely') {
      this.query.set('');
      this.timely.set('No');
      this.stateCode.set('');
      this.notify(this.t().toastUntimely);
    } else if (preset === 'fcra') {
      this.query.set('credit reporting');
      this.timely.set('ALL');
      this.stateCode.set('');
    } else if (preset === 'fdcpa') {
      this.query.set('debt collection');
      this.timely.set('ALL');
      this.stateCode.set('');
    } else if (preset === 'fraud') {
      this.query.set('unauthorized');
      this.timely.set('ALL');
      this.stateCode.set('');
    } else if (preset === 'fl') {
      this.query.set('');
      this.timely.set('ALL');
      this.stateCode.set('FL');
      this.notify(this.t().toastFl);
    }
    this.loadComplaints();
  }

  clearSearch(): void {
    this.query.set('');
    this.loadComplaints();
  }

  triggerTriage(item: ComplaintItem): void {
    this.selectedComplaintId.set(item.complaint_id);
    this.loadingTriage.set(true);
    this.triageResult.set(null);
    this.errorMsg.set(null);

    this.service.runTriage(item.complaint_id).subscribe({
      next: (res) => {
        this.triageResult.set(res);
        this.loadingTriage.set(false);
        this.notify(`${this.t().toastTriageOk} #${item.complaint_id}`);
      },
      error: () => {
        this.errorMsg.set(this.t().errTriage);
        this.loadingTriage.set(false);
      },
    });
  }

  copyHash(hash: string): void {
    navigator.clipboard.writeText(hash);
    this.notify(this.t().toastHashCopied);
  }

  exportTriageJson(): void {
    const res = this.triageResult();
    if (!res?.triage) return;

    const payload = {
      exported_at: new Date().toISOString(),
      source: 'Vertex-FinGuard (Vertex Coders LLC)',
      record_hash_sha256: res.record_hash,
      compliance_triage: res.triage,
    };

    const filename = `finguard-${res.triage.complaint_id}.json`;
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
    this.notify(`${this.t().toastExported} ${filename}`);
  }

  toggleGuide(): void {
    this.guideOpen.update((v) => !v);
  }

  hasNarrative(item: ComplaintItem): boolean {
    return !!item.narrative && item.narrative.trim() !== '' && item.narrative.trim() !== 'N/A';
  }

  private notify(msg: string): void {
    this.snackBar.open(msg, 'OK', { duration: 2800, horizontalPosition: 'end', verticalPosition: 'bottom' });
  }
}