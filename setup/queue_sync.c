/* Wait for each renderer timeline submission before the host continues.
 * Pinned x86_64 svulkan2 ABI: this + six const-reference arguments + vk::Fence.
 * Does not alter submitted command buffers, shaders, camera or denoiser inputs.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>

#define SUBMIT "_ZN8svulkan24core5Queue6submitERKN2vk23ArrayProxyNoTemporariesIKNS2_13CommandBufferEEERKNS3_IKNS2_9SemaphoreEEERKNS3_IKNS2_5FlagsINS2_21PipelineStageFlagBitsEEEEERKNS3_IKmEESD_SO_NS2_5FenceE"
#define IDLE "_ZNK8svulkan24core5Queue8waitIdleEv"
typedef void (*submit_fn)(void *, const void *, const void *, const void *,
                          const void *, const void *, const void *, void *);
typedef void (*idle_fn)(const void *);

void synchronized_submit(void *, const void *, const void *, const void *,
                         const void *, const void *, const void *, void *) __asm__(SUBMIT);

static submit_fn original;
static idle_fn wait_idle;

static void resolve_queue(void) {
    /* Match the renderer already loaded by SAPIEN, even when the build and
     * evaluation environments have different absolute paths. */
    void *library = dlopen("libsvulkan2.so", RTLD_NOW | RTLD_NOLOAD);
    if (!library) {
        fprintf(stderr, "QUEUE_SYNC: expected SAPIEN's libsvulkan2.so to be loaded\n");
        abort();
    }
    original = (submit_fn)dlsym(library, SUBMIT);
    wait_idle = (idle_fn)dlsym(library, IDLE);
    if (!original || !wait_idle || original == synchronized_submit) {
        fprintf(stderr, "QUEUE_SYNC: incompatible queue ABI, expected SAPIEN 3.0.0b1\n");
        abort();
    }
    fprintf(stderr, "QUEUE_SYNC: timeline submission barrier enabled\n");
}

void synchronized_submit(void *queue, const void *commands, const void *wait_semaphores,
                         const void *wait_stages, const void *wait_values,
                         const void *signal_semaphores, const void *signal_values,
                         void *fence) {
    static pthread_once_t once = PTHREAD_ONCE_INIT;
    pthread_once(&once, resolve_queue);
    original(queue, commands, wait_semaphores, wait_stages, wait_values,
             signal_semaphores, signal_values, fence);
    wait_idle(queue);
}
