import { assets } from '../assets.js';
import { BrandLogo } from './BrandLogo.js';
const navItems = [
    { route: 'dashboard', label: 'Home', desktopLabel: 'Painel de controle', icon: assets.home },
    { route: 'prescription', label: 'Adicionar', desktopLabel: 'Nova prescrição', icon: assets.add },
    { route: 'alerts', label: 'Alerta', desktopLabel: 'Alertas de segurança', icon: assets.alert },
    { route: 'profile', label: 'Perfil', desktopLabel: 'Perfil', icon: assets.profile },
];
const desktopItems = [
    { route: 'patients', desktopLabel: 'Pacientes', icon: assets.profile },
    { route: 'history', desktopLabel: 'Histórico', icon: assets.prescriptions },
];
export function BottomNav(props) {
    const activeRoute = ['patientDetail', 'patientForm'].includes(props.active) ? 'patients' : props.active;
    const renderItem = (item, desktopOnly = false) => React.createElement('button', {
        key: item.route, type: 'button',
        className: `${activeRoute === item.route ? 'active' : ''}${desktopOnly ? ' desktop-nav-only' : ''}`.trim(),
        'aria-current': activeRoute === item.route ? 'page' : undefined,
        onClick: () => props.onNavigate(item.route),
    }, React.createElement('img', {className:'nav-icon',src:item.icon,alt:''}),
        !desktopOnly && React.createElement('span',{className:'mobile-nav-label'},item.label),
        React.createElement('span',{className:'desktop-nav-label'},item.desktopLabel));
    return React.createElement('nav', {className:'nav','aria-label':'Navegação principal'},
        React.createElement('div',{className:'desktop-nav-brand'},React.createElement(BrandLogo,{variant:'mark'}),
            React.createElement('div',null,React.createElement('strong',null,'Dose Safe'),React.createElement('small',null,'Apoio à prescrição'))),
        navItems.map(item => renderItem(item)),
        desktopItems.map(item => renderItem(item,true)),
        React.createElement('div',{className:'desktop-nav-footer'},React.createElement('strong',null,'Versão 1.9.0'),
            React.createElement('small',null,'Protótipo acadêmico · uso simulado')));
}
