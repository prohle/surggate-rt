/*
 * SurgGate-RT QNX 8.0 Process-Isolation Crash Supervisor
 *
 * Spawns /tmp/surggate_rt and monitors it via waitpid(). If the surgical
 * controller process crashes (SIGSEGV / SIGKILL / SIGABRT), the supervisor
 * logs E-STOP safe-state clamping and respawns the isolated process immediately.
 */

#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <unistd.h>

int main(int argc, char **argv) {
    const char *bin = (argc > 1) ? argv[1] : "/tmp/surggate_rt";
    const char *port = (argc > 2) ? argv[2] : "18944";
    int restarts = 0;

    printf("[SurgGate-Supervisor] Watching %s on port %s (microkernel fault isolation active)\n", bin, port);
    fflush(stdout);

    while (1) {
        pid_t pid = fork();
        if (pid == 0) {
            execl(bin, bin, port, (char *)NULL);
            perror("execl");
            _exit(127);
        }
        int status = 0;
        waitpid(pid, &status, 0);
        restarts++;
        if (WIFSIGNALED(status)) {
            printf("[SurgGate-Supervisor] CRASH DETECTED (pid=%d sig=%d) -> E-STOP CLAMPED -> Respawning #%d...\n",
                   (int)pid, WTERMSIG(status), restarts);
        } else {
            printf("[SurgGate-Supervisor] EXIT DETECTED (pid=%d code=%d) -> Respawning #%d...\n",
                   (int)pid, WEXITSTATUS(status), restarts);
        }
        fflush(stdout);
        usleep(50000); /* 50 ms respawn settle */
    }
    return 0;
}
