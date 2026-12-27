import React from "react";

const paths = {
  unmarkedFilter: "M2 3h16l-8 9v7l-4 2v-9z M14 12l8 8 M22 12l-8 8",
  markedFilter: "M2 3h16l-8 9v7l-4 2v-9z M18 10l1.5 3 3.5.5-2.5 2.5.6 3.5-3.1-1.6-3.1 1.6.6-3.5-2.5-2.5 3.5-.5z",
  edit: "M4 16L16 4l4 4L8 20H4z M13 7l4 4",
  up: "M12 20V4 M5 11l7-7 7 7",
  down: "M12 4v16 M5 13l7 7 7-7",
  previous: "M15 5l-7 7 7 7",
  next: "M9 5l7 7-7 7",
  search: "M16 16l5 5 M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0",
  clear: "M6 6l12 12 M18 6L6 18",
  refresh: "M20 10a8 8 0 1 0-1 7 M20 4v6h-6",
  download: "M12 3v12 M7 10l5 5 5-5 M5 16v4h14v-4",
  open: "M13 5h6v6 M19 5l-9 9 M19 13v5a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5",
  conversation: "M4 5h16v11H9l-5 4V5z M8 9h8 M8 12h5"
};

export default function UiIcon({name}) {
  return <svg className="ui-icon" aria-hidden="true" focusable="false" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]}/></svg>;
}
