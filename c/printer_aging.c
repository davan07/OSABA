#include <stdio.h>

#define MAX 20

struct Job {
  int id;
  int at;       // Arrival time
  int bt;       // Printing time
  int priority; // 1 = highest priority
  int effPriority;
  int done;
  int ct; // Completion time
};

int main() {
  struct Job jobs[MAX];
  int n, limit, agingInterval;
  int time = 0;
  int completed = 0;

  float totalWT = 0;
  float totalTAT = 0;

  printf("Enter number of print jobs: ");
  if (scanf("%d", &n) != 1 || n <= 0 || n > MAX) {
    printf("Invalid number of jobs.\n");
    return 0;
  }

  printf("Enter observation time limit: ");
  if (scanf("%d", &limit) != 1 || limit <= 0) {
    printf("Invalid observation time limit.\n");
    return 0;
  }

  printf("Enter aging interval (time units per priority boost): ");
  if (scanf("%d", &agingInterval) != 1 || agingInterval <= 0) {
    printf("Invalid aging interval.\n");
    return 0;
  }

  // Input
  for (int i = 0; i < n; i++) {
    jobs[i].id = i + 1;
    jobs[i].done = 0;

    printf("\nEnter Arrival Time of J%d: ", i + 1);
    scanf("%d", &jobs[i].at);

    printf("Enter Printing Time of J%d: ", i + 1);
    scanf("%d", &jobs[i].bt);

    printf("Enter Priority of J%d: ", i + 1);
    scanf("%d", &jobs[i].priority);

    jobs[i].effPriority = jobs[i].priority;

    if (jobs[i].at < 0 || jobs[i].bt <= 0 || jobs[i].priority <= 0) {
      printf("Invalid job details.\n");
      return 0;
    }
  }

  printf("\n--- PRINTING ORDER (WITH AGING) ---\n");

  // Priority scheduling with aging
  while (time < limit) {
    int best = -1;
    int bestEff = 0;

    // Find highest-effective-priority arrived job
    for (int i = 0; i < n; i++) {
      if (jobs[i].done == 0 && jobs[i].at <= time) {
        int waited = time - jobs[i].at;
        int eff = jobs[i].priority - (waited / agingInterval);
        if (eff < 1) {
          eff = 1;
        }

        if (best == -1 || eff < bestEff ||
            (eff == bestEff && jobs[i].at < jobs[best].at)) {
          best = i;
          bestEff = eff;
        }
      }
    }

    // No job has arrived yet
    if (best == -1) {
      int nextArrival = -1;

      for (int i = 0; i < n; i++) {
        if (jobs[i].done == 0) {
          if (nextArrival == -1 || jobs[i].at < nextArrival) {
            nextArrival = jobs[i].at;
          }
        }
      }

      if (nextArrival == -1 || nextArrival >= limit)
        break;

      time = nextArrival;
      continue;
    }

    // Print selected job
    int start = time;

    time = time + jobs[best].bt;

    jobs[best].ct = time;
    jobs[best].effPriority = bestEff;
    jobs[best].done = 1;
    completed++;

    printf("J%d : %d to %d [Base P=%d, Eff P=%d]\n", jobs[best].id, start, time,
           jobs[best].priority, bestEff);
  }

  // Display completed jobs
  printf("\n--- COMPLETED JOBS ---\n");

  printf("\nJob\tAT\tBT\tPriority\tEffP\tCT\tTAT\tWT\n");

  for (int i = 0; i < n; i++) {
    if (jobs[i].done == 1) {
      int tat = jobs[i].ct - jobs[i].at;
      int wt = tat - jobs[i].bt;

      printf("J%d\t%d\t%d\t%d\t\t%d\t%d\t%d\t%d\n", jobs[i].id, jobs[i].at,
             jobs[i].bt, jobs[i].priority, jobs[i].effPriority, jobs[i].ct, tat,
             wt);

      totalWT += wt;
      totalTAT += tat;
    }
  }

  if (completed > 0) {
    printf("\nAverage Waiting Time = %.2f", totalWT / completed);
    printf("\nAverage Turnaround Time = %.2f\n", totalTAT / completed);
  }

  // Display jobs still waiting
  printf("\n--- JOBS STILL WAITING ---\n");

  int waiting = 0;

  for (int i = 0; i < n; i++) {
    if (jobs[i].done == 0 && jobs[i].at <= time) {
      int waited = time - jobs[i].at;
      int eff = jobs[i].priority - (waited / agingInterval);
      if (eff < 1) {
        eff = 1;
      }
      printf("J%d : Priority = %d (Eff = %d), Waiting Time = %d\n", jobs[i].id,
             jobs[i].priority, eff, waited);

      waiting++;
    }
  }

  if (waiting == 0)
    printf("No jobs are waiting.\n");

  printf("\nTotal completed jobs = %d\n", completed);
  printf("Total waiting jobs = %d\n", waiting);

  return 0;
}
