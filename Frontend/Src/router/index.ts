import { renderInputPage } from '../pages/inputPage';
import { renderLoadingPage } from '../pages/loadingPage';
import { renderResultPage } from '../pages/resultPage';

type RouteHandler = () => void;

const routes: Record<string, RouteHandler> = {
  '#/':        renderInputPage,
  '#/loading': renderLoadingPage,
  '#/result':  renderResultPage,
};

function navigate(): void {
  const hash = location.hash || '#/';
  const render = routes[hash] ?? renderInputPage;
  render();
}

export function initRouter(): void {
  window.addEventListener('hashchange', navigate);
  navigate();
}

export function goTo(path: '#/' | '#/loading' | '#/result'): void {
  location.hash = path;
}
