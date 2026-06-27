export const PRESENTER_VIEW_CHANNEL = 'presenter-view';

export interface PresenterSlidePreview {
  slide_path: string;
  title: string;
  image_url: string;
  caption: string;
}

export interface PresenterUpdatePayload {
  lesson_path: string;
  notes_path: string;
  presenter_notes: string;
  current: {
    slide_path: string;
    title: string;
  };
  next: PresenterSlidePreview | null;
}

export type PresenterChannelMessage =
  | { type: 'presenter_update'; payload: PresenterUpdatePayload }
  | { type: 'request_state' };
