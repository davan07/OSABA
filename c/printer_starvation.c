#include <stdio.h>

#define MAX 20

struct Job {
  int id;
  int at;       // Arrival time
  int bt;       // Printing time
  int priority; // 1 = highest priority
  int done;
  int ct; // Completion time
};

int main() {
  struct Job jobs[MAX];
  int n, limit;
  int time = 0;
  int completed = 0;

  float totalWT = 0;
  float totalTAT = 0;

  printf("Enter number of print jobs: ");
  scanf("%d", &n);

  if (n <= 0 || n > MAX) {
    printf("Invalid number of jobs.\n");
    return 0;
  }

  printf("Enter observation time limit: ");
  scanf("%d", &limit);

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

    if (jobs[i].at < 0 || jobs[i].bt <= 0 || jobs[i].priority <= 0) {
      printf("Invalid job details.\n");
      return 0;
    }
  }

  printf("\n--- PRINTING ORDER ---\n");

  // Priority scheduling
  while (time < limit) {
    int best = -1;

    // Find highest-priority arrived job
    for (int i = 0; i < n; i++) {
      if (jobs[i].done == 0 && jobs[i].at <= time) {
        if (best == -1 || jobs[i].priority < jobs[best].priority ||
            (jobs[i].priority == jobs[best].priority &&
             jobs[i].at < jobs[best].at)) {
          best = i;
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
    jobs[best].done = 1;
    completed++;

    printf("J%d : %d to %d\n", jobs[best].id, start, time);
  }

  // Display completed jobs
  printf("\n--- COMPLETED JOBS ---\n");

  printf("\nJob\tAT\tBT\tPriority\tCT\tTAT\tWT\n");

  for (int i = 0; i < n; i++) {
    if (jobs[i].done == 1) {
      int tat = jobs[i].ct - jobs[i].at;
      int wt = tat - jobs[i].bt;

      printf("J%d\t%d\t%d\t%d\t\t%d\t%d\t%d\n", jobs[i].id, jobs[i].at,
             jobs[i].bt, jobs[i].priority, jobs[i].ct, tat, wt);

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
      printf("J%d : Priority = %d, Waiting Time = %d\n", jobs[i].id,
             jobs[i].priority, time - jobs[i].at);

      waiting++;
    }
  }

  if (waiting == 0)
    printf("No jobs are waiting.\n");

  printf("\nTotal completed jobs = %d\n", completed);
  printf("Total waiting jobs = %d\n", waiting);

  return 0;
}
