// Nectar Macro: local VNC framebuffer and keyboard, independent relative Wayland pointer.
#include <SDL.h>
#include <rfb/rfbclient.h>
#include <linux/input-event-codes.h>
#include <xkbcommon/xkbcommon.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "pointer.h"

static struct wl_display *game;
static struct zwlr_virtual_pointer_manager_v1 *manager;
static struct zwlr_virtual_pointer_v1 *pointer;
static int dirty, buttons, locked;
static double sensitivity=0.80;
static uint32_t held[SDL_NUM_SCANCODES];
static SDL_Window *window;

static void bind_global(void *data,struct wl_registry *r,uint32_t id,const char *name,uint32_t ver){
    if (!strcmp(name,zwlr_virtual_pointer_manager_v1_interface.name))
        manager=wl_registry_bind(r,id,&zwlr_virtual_pointer_manager_v1_interface,1);
}
static void removed(void *data,struct wl_registry *r,uint32_t id){}
static const struct wl_registry_listener listener={bind_global,removed};
static void updated(rfbClient *c){dirty=1;}
static void flush_mouse(void){
    zwlr_virtual_pointer_v1_frame(pointer);
    wl_display_flush(game);
}
static void motion(int dx,int dy){
    zwlr_virtual_pointer_v1_motion(pointer,SDL_GetTicks(),
            wl_fixed_from_double(sensitivity*dx),wl_fixed_from_double(sensitivity*dy));
    flush_mouse();
}
static void button(int id,int down){
    if(id<1||id>3)return;
    const int codes[]={0,BTN_LEFT,BTN_MIDDLE,BTN_RIGHT};
    if(down) buttons|=1<<id; else buttons&=~(1<<id);
    zwlr_virtual_pointer_v1_button(pointer,SDL_GetTicks(),codes[id],down);
    flush_mouse();
}
static void title(void);
static void lock(int on){
    if(locked==on)return;
    if(SDL_SetRelativeMouseMode(on?SDL_TRUE:SDL_FALSE)<0){
        fprintf(stderr,"Mouse capture: %s\n",SDL_GetError());
        return;
    }
    SDL_SetWindowMouseGrab(window,on?SDL_TRUE:SDL_FALSE);
    locked=on;
    title();
    SDL_ShowCursor(SDL_DISABLE);
}
// Keep the game-space click point independent of relative camera deltas.
enum { REST_IDLE, REST_ANCHOR, REST_NUDGE, REST_FINAL };
static int restoring,px,py,pinned;
static Uint32 released, restore_since;
static void absolute_at(rfbClient *c,int x,int y){
    zwlr_virtual_pointer_v1_motion_absolute(pointer,SDL_GetTicks(),x,y,c->width,c->height);
    flush_mouse();
}
static void position(rfbClient *c,int x,int y){
    px=SDL_clamp(x,0,c->width-1);
    py=SDL_clamp(y,0,c->height-1);
    absolute_at(c,px,py);
}
// Drop the compositor grab immediately. Sober's pointer settles separately.
static void capture_mode(rfbClient *c,int sticky){
    if(sticky || (buttons & (1<<SDL_BUTTON_RIGHT))){
        restoring=0;
        lock(1);
    }else if(locked){
        int x,y;
        SDL_RenderLogicalToWindow(SDL_GetRenderer(window),px,py,&x,&y);
        SDL_WarpMouseInWindow(window,x,y);
        lock(0);
        released=restore_since=SDL_GetTicks();
        pinned=1;
        restoring=REST_ANCHOR;
    }
}
static void move_cursor(rfbClient *c,SDL_MouseMotionEvent m,int sticky){
    if(locked){motion(m.xrel,m.yrel);return;}
    // Ignore the synthetic unlock event, not subsequent physical movement.
    if(pinned && ((!m.xrel && !m.yrel) ||
       (SDL_GetTicks()-released<40 && (abs(m.x-px)>80 || abs(m.y-py)>80))))return;
    pinned=0;
    if(restoring){
        px=SDL_clamp(m.x,0,c->width-1);
        py=SDL_clamp(m.y,0,c->height-1);
    }else position(c,m.x,m.y);
}
// Sober may consume the first absolute event as the end of a drag. Keep
// the original 50/50/35 ms settle intervals without sleeping in the viewer
// during a release or a new turn. Never run multiple phases to catch up.
static Uint32 restore_wait(Uint32 now){
    Uint32 interval=restoring==REST_FINAL?35:50, elapsed=now-restore_since;
    return elapsed<interval?interval-elapsed:0;
}
static void restore_tick(rfbClient *c){
    Uint32 now=SDL_GetTicks();
    if(!restoring || restore_wait(now))return;
    int x=px;
    if(restoring==REST_NUDGE)
        x=px==0?SDL_min(1,c->width-1):px-1;
    absolute_at(c,x,py); // Do not overwrite the real anchor with the nudge.
    restoring=restoring==REST_FINAL?REST_IDLE:restoring+1;
    restore_since=now;
}
static void settle_before_click(rfbClient *c){
    // Preserve the click-position guard for a real left/middle click only.
    while(restoring){
        Uint32 wait=restore_wait(SDL_GetTicks());
        if(wait)SDL_Delay(wait);
        restore_tick(c);
    }
}
static void mouse_button(rfbClient *c,SDL_MouseButtonEvent b,int sticky){
    int down=b.type==SDL_MOUSEBUTTONDOWN;
    if(down && restoring){
        if(b.button==SDL_BUTTON_RIGHT){
            // Re-grab now, not after three restore frames. Send any pinned
            // anchor before the button: no absolute warp during the drag.
            if(pinned)absolute_at(c,px,py);
            restoring=REST_IDLE;
        }else settle_before_click(c);
    }
    if(down && !locked && !pinned)position(c,b.x,b.y);
    button(b.button,down);
    if(b.button==SDL_BUTTON_RIGHT)capture_mode(c,sticky);
}
static void release_all(rfbClient *c){
    for(int i=1;i<=3;i++)if(buttons&(1<<i))button(i,0);
    for(int i=0;i<SDL_NUM_SCANCODES;i++)if(held[i]){
        SendKeyEvent(c,held[i],0);held[i]=0;
    }
    pinned=restoring=0;
    lock(0);
}
static uint32_t symbol(SDL_Keycode k){
    switch(k){
        case SDLK_ESCAPE:return XKB_KEY_Escape;
        case SDLK_RETURN:return XKB_KEY_Return;
        case SDLK_BACKSPACE:return XKB_KEY_BackSpace;
        case SDLK_TAB:return XKB_KEY_Tab;
        case SDLK_LSHIFT:return XKB_KEY_Shift_L;
        case SDLK_RSHIFT:return XKB_KEY_Shift_R;
        case SDLK_LCTRL:return XKB_KEY_Control_L;
        case SDLK_RCTRL:return XKB_KEY_Control_R;
        case SDLK_LALT:return XKB_KEY_Alt_L;
        case SDLK_RALT:return XKB_KEY_Alt_R;
        case SDLK_LEFT:return XKB_KEY_Left;
        case SDLK_RIGHT:return XKB_KEY_Right;
        case SDLK_UP:return XKB_KEY_Up;
        case SDLK_DOWN:return XKB_KEY_Down;
        default:return k>31 && k<127 ? k:0;
    }
}
static void title(void){
    char label[200];
    snprintf(label,sizeof label,"Nectar Macro • Sober   |   %s  %.0f%%   |   F6 −   F7 +   F9 отпустить   F11 экран",locked?"Захват":"Свободно",100*sensitivity);
    SDL_SetWindowTitle(window,label);
}
int main(int argc,char **argv){
    if(argc<3 || !getenv("WAYLAND_DISPLAY") || !strcmp(getenv("WAYLAND_DISPLAY"),argv[2])
        || strncmp(argv[2],"wayland-",8) || argv[1][0]!='/')return 2;
    unsetenv("WAYLAND_SOCKET");
    game=wl_display_connect(argv[2]);
    if(!game)return 3;
    struct wl_registry *reg=wl_display_get_registry(game);
    wl_registry_add_listener(reg,&listener,NULL);
    if(wl_display_roundtrip(game)<0||!manager)return 4;
    pointer=zwlr_virtual_pointer_manager_v1_create_virtual_pointer(manager,NULL);
    wl_display_roundtrip(game);
    rfbClient *c=rfbGetClient(8,3,4);
    c->serverHost=strdup(argv[1]);c->serverPort=0;
    c->appData.shareDesktop=1;
    c->appData.encodingsString="raw";
    c->appData.useRemoteCursor=FALSE;
    c->FinishedFrameBufferUpdate=updated;
    if(!rfbInitClient(c,NULL,NULL))return 5;
    if(SDL_Init(SDL_INIT_VIDEO)<0)return 6;
    SDL_Rect bounds={0,0,1280,920};SDL_GetDisplayUsableBounds(0,&bounds);
    int h=SDL_min(bounds.h-100,c->height);
    window=SDL_CreateWindow("Sober",SDL_WINDOWPOS_CENTERED,SDL_WINDOWPOS_CENTERED,
                  h*c->width/c->height,h,SDL_WINDOW_RESIZABLE|SDL_WINDOW_HIDDEN);
    SDL_Renderer *renderer=SDL_CreateRenderer(window,-1,0);
    if(!renderer){fprintf(stderr,"%s\n",SDL_GetError());return 7;}
    SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY,"linear");
    SDL_SetHint("SDL_MOUSE_RELATIVE_SCALING","0");
    SDL_RenderSetLogicalSize(renderer,c->width,c->height);
    int fmt=SDL_MasksToPixelFormatEnum(32,255<<c->format.redShift,255<<c->format.greenShift,255<<c->format.blueShift,0);
    SDL_Texture *tex=SDL_CreateTexture(renderer,fmt,SDL_TEXTUREACCESS_STREAMING,c->width,c->height);
    if(!tex){fprintf(stderr,"%s\n",SDL_GetError());return 8;}
    px=c->width/2; py=c->height/2;
    int test=argc>3, frames=0,done=0,sticky=0;
    if(!test)SDL_ShowWindow(window);
    SDL_ShowCursor(SDL_DISABLE);title();
    uint32_t start=SDL_GetTicks();
    while(!done){
        SDL_Event e;
        while(SDL_PollEvent(&e)){
            if(e.type==SDL_QUIT)done=1;
            if(e.type==SDL_WINDOWEVENT && e.window.event==SDL_WINDOWEVENT_FOCUS_LOST){
                release_all(c);
            }
            if(e.type==SDL_WINDOWEVENT && e.window.event==SDL_WINDOWEVENT_FOCUS_GAINED)
                lock(sticky);
            if(!(SDL_GetWindowFlags(window)&SDL_WINDOW_INPUT_FOCUS) && 
               e.type>=SDL_KEYDOWN && e.type<=SDL_MOUSEWHEEL){
                continue;
            }
            if(test)continue;
            if(e.type==SDL_MOUSEMOTION){
                move_cursor(c,e.motion,sticky);
            }else if(e.type==SDL_MOUSEBUTTONDOWN||e.type==SDL_MOUSEBUTTONUP){
                mouse_button(c,e.button,sticky);
            }else if(e.type==SDL_MOUSEWHEEL){
                zwlr_virtual_pointer_v1_axis_discrete(pointer,SDL_GetTicks(),0,
                    wl_fixed_from_int(-10*e.wheel.y),-e.wheel.y);
                flush_mouse();
            }else if((e.type==SDL_KEYDOWN||e.type==SDL_KEYUP)&&!e.key.repeat){
                int down=e.type==SDL_KEYDOWN,sc=e.key.keysym.scancode;
                SDL_Keycode key=e.key.keysym.sym;
                if(down && (key==SDLK_F6||key==SDLK_F7)){
                    sensitivity=SDL_clamp(sensitivity+(key==SDLK_F6?-.1:.1),.05,3.);
                    title();
                }
                else if(down && key==SDLK_F9){
                    sticky=0;
                    release_all(c);
                }
                else if(down && key==SDLK_F11)
                    SDL_SetWindowFullscreen(window,SDL_GetWindowFlags(window)&SDL_WINDOW_FULLSCREEN?0:SDL_WINDOW_FULLSCREEN_DESKTOP);
                else if(sc>0 && sc<SDL_NUM_SCANCODES){
                    // Roblox toggles Shift Lock on press, not on release.
                    if(down && (sc==SDL_SCANCODE_LSHIFT || sc==SDL_SCANCODE_RSHIFT)){
                        sticky=!sticky;
                        capture_mode(c,sticky);
                    }
                    uint32_t sym=down?symbol(key):held[sc];
                    if(sym){SendKeyEvent(c,sym,down);held[sc]=down?sym:0;}
                }
            }
        }
        restore_tick(c);
        int ready=WaitForMessage(c,3000);
        if(ready<0 || (ready && !HandleRFBServerMessage(c)))break;
        if(dirty){
            dirty=0;
            SDL_UpdateTexture(tex,NULL,c->frameBuffer,c->width*4);
            SDL_RenderClear(renderer);SDL_RenderCopy(renderer,tex,NULL,NULL);SDL_RenderPresent(renderer);
            if(!frames++)fprintf(stderr,"Sober camera connected %dx%d\n",c->width,c->height);
        }
        if(test && (frames>=2||SDL_GetTicks()-start>4000))done=1;
    }
    release_all(c);
    wl_display_roundtrip(game);
    wl_display_disconnect(game);
    SDL_Quit();
    free(c->frameBuffer);rfbClientCleanup(c);
    return frames?0:9;
}
