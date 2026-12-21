/* Offline event replay for the camera viewer; no display, socket or input device. */
#include <assert.h>
#include <stdio.h>
#include <SDL.h>
#include "pointer.h"
static Uint32 now, slept;
static int absolute_count, ax[128], ay[128], relative_count, button_count, last_button, last_state;
static wl_fixed_t relx,rely;
static Uint32 ticks(void){return now;}
static void delay(Uint32 n){now+=n;slept+=n;}
#define SDL_GetTicks ticks
#define SDL_Delay delay
#define SDL_SetRelativeMouseMode(on) (0)
#define SDL_SetWindowMouseGrab(w,on) ((void)0)
#define SDL_SetWindowTitle(w,t) ((void)0)
#define SDL_ShowCursor(c) ((void)0)
#define SDL_WarpMouseInWindow(w,x,y) ((void)0)
#define SDL_RenderLogicalToWindow(r,px,py,x,y) ((void)0)
#define wl_display_flush(g) ((void)0)
#define zwlr_virtual_pointer_v1_frame(p) ((void)0)
#define zwlr_virtual_pointer_v1_motion(p,t,x,y) (relative_count++,relx+=(x),rely+=(y))
#define zwlr_virtual_pointer_v1_motion_absolute(p,t,x,y,w,h) (ax[absolute_count]=(x),ay[absolute_count++]=(y))
#define zwlr_virtual_pointer_v1_button(p,t,b,s) (button_count++,last_button=(b),last_state=(s))
#define main viewer_entry_not_used
#include "camera.c"
#undef main
static rfbClient fake;
static void click(int id,int down){
    SDL_MouseButtonEvent e={.button=id,.type=down?SDL_MOUSEBUTTONDOWN:SDL_MOUSEBUTTONUP,.x=320,.y=260};
    mouse_button(&fake,e,0);
}
static void motion_event(int x,int y,int dx,int dy){
    SDL_MouseMotionEvent m={.x=x,.y=y,.xrel=dx,.yrel=dy};
    move_cursor(&fake,m,0);
}
static void reset_fake(void){
    fake.width=640;fake.height=520;px=320;py=260;
    buttons=locked=pinned=restoring=relative_count=absolute_count=button_count=0;
    relx=rely=slept=0;now=100;
}
static void advance(Uint32 n){now+=n;restore_tick(&fake);}
static void begin_drag(void){click(SDL_BUTTON_RIGHT,1);assert(locked);}
static void end_drag(void){click(SDL_BUTTON_RIGHT,0);assert(!locked);}
static void fast_regrab(void){
    reset_fake();begin_drag();end_drag();
    now+=15;begin_drag();
    assert(slept==0 && restoring==REST_IDLE && last_button==BTN_RIGHT && last_state==1);
    int origin=absolute_count;
    for(int i=0;i<80;++i){now+=2;motion_event(320,260,5,-5);restore_tick(&fake);}
    assert(relative_count==80 && absolute_count==origin && slept==0);
    assert(relx==80*wl_fixed_from_double(5*.80) && rely==80*wl_fixed_from_double(-5*.80));
}
static void release_phases(void){
    reset_fake();begin_drag();end_drag();int base=absolute_count;
    advance(49);assert(absolute_count==base);
    advance(1);assert(absolute_count==base+1 && ax[base]==320);
    advance(50);assert(absolute_count==base+2 && ax[base+1]==319 && px==320);
    advance(34);assert(absolute_count==base+2);
    advance(1);assert(absolute_count==base+3 && ax[base+2]==320 && !restoring && !slept);
    for(int i=base;i<absolute_count;i++)assert(ay[i]==260);
}
static void regrab_after_nudge(void){
    reset_fake();begin_drag();end_drag();
    advance(50);advance(50);assert(ax[absolute_count-1]==319);
    begin_drag();assert(!restoring && slept==0 && ax[absolute_count-1]==320);
    int base=absolute_count;advance(300);
    assert(base==absolute_count); // No delayed warp after re-grabbing.
}
static void lost_focus(void){
    reset_fake();begin_drag();end_drag();advance(50);
    release_all(&fake);int base=absolute_count;
    advance(1000);assert(absolute_count==base && restoring==0 && slept==0 && !buttons);
    reset_fake();begin_drag();release_all(&fake);advance(1000);
    assert(!locked && !buttons && last_button==BTN_RIGHT && last_state==0);
}
static void click_guard_and_cursor(void){
    reset_fake();begin_drag();end_drag();
    motion_event(30,60,0,0); // synthetic warp, ignored
    assert(px==320 && py==260);
    now+=70;motion_event(324,265,4,5);
    assert(!pinned && px==324 && py==265);
    restore_tick(&fake);advance(50);assert(ax[absolute_count-1]==323 && px==324);
    click(SDL_BUTTON_LEFT,1);
    assert(slept==35 && last_button==BTN_LEFT && last_state==1 && !restoring);
    assert(ax[absolute_count-2]==324 && ay[absolute_count-2]==265);
}
static void wrap_and_late_frames(void){
    reset_fake();now=UINT32_MAX-20;begin_drag();end_drag();
    int base=absolute_count;
    advance(49);assert(base==absolute_count);
    advance(1000);assert(base+1==absolute_count);
    advance(0);assert(base+1==absolute_count); // don't batch a missed interval
    advance(50);advance(35);assert(base+3==absolute_count && !restoring && !slept);
}
int main(void){
    fast_regrab();release_phases();regrab_after_nudge();lost_focus();
    click_guard_and_cursor();wrap_and_late_frames();
    puts("OK: re-grab, sustained drag, restore, cancellation, click guard, timer wrap");
    return 0;
}
