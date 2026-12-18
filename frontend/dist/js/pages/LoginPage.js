import { assets } from '../assets.js';
import { api } from '../services/api.js';
import { BrandLogo } from '../components/BrandLogo.js';
export class LoginPage extends React.Component {
    constructor() {
        super(...arguments);
        this.state = {
            email: '',
            password: '',
            demoMode: false,
            busy: false,
            showPassword: false,
        };
        this.handleSubmit = async (event) => {
            event.preventDefault();
            this.setState({ busy: true });
            try {
                const response = await api('/api/auth/login', {
                    method: 'POST',
                    body: {
                        email: this.state.email,
                        password: this.state.password,
                    },
                });
                this.props.onToast('Login realizado');
                this.props.onLogin(response.user);
            }
            catch (error) {
                this.props.onToast(error.message, true);
            }
            finally {
                this.setState({ busy: false });
            }
        };
    }
    componentDidMount() {
        this.mounted = true;
        api('/api/health').then(data => {
            if (this.mounted && data.demo_mode === true) this.setState(state => ({
                demoMode: true,
                ...(state.email || state.password || this.credentialsTouched ? {} : {email: 'claudio@dosesafe.local', password: 'DoseSafe123!'})
            }));
        }).catch(() => {});
    }
    componentWillUnmount() { this.mounted = false; }
    render() {
        return (React.createElement("div", { className: "phone auth-phone" },
            React.createElement("section", { className: "login login-figma" },
                React.createElement("img", { className: "auth-texture", src: assets.splashBackground, alt: "", "aria-hidden": "true" }),
                React.createElement("div", { className: "auth-brand-panel" },
                    React.createElement(BrandLogo, { variant: "login", className: "login-logo" }),
                    React.createElement("div", { className: "auth-desktop-intro" },
                        React.createElement("h1", null, "Conferência de prescrições"),
                        React.createElement("p", null, "Organize pacientes, registre prescrições simuladas e revise os alertas das regras disponíveis."),
                        React.createElement("small", null, "Protótipo acadêmico · versão 1.9.0 · não destinado ao uso assistencial."))),
                React.createElement("form", { onSubmit: this.handleSubmit, className: "login-form" },
                    React.createElement("div", { className: "field" },
                        React.createElement("label", { className: "label", htmlFor: "login-email" }, "E-mail"),
                        React.createElement("input", { id: "login-email", className: "input", type: "email", autoComplete: "username", value: this.state.email, onChange: (event) => { this.credentialsTouched = true; this.setState({ email: event.target.value }); }, required: true })),
                    React.createElement("div", { className: "field" },
                        React.createElement("label", { className: "label", htmlFor: "login-password" }, "Senha"),
                        React.createElement("div", { className: "password-field" },
                            React.createElement("input", { id: "login-password", className: "input", type: this.state.showPassword ? 'text' : 'password', autoComplete: "current-password", value: this.state.password, onChange: (event) => { this.credentialsTouched = true; this.setState({ password: event.target.value }); }, required: true }),
                            React.createElement("button", { type: "button", className: "password-toggle", "aria-label": this.state.showPassword ? 'Ocultar senha' : 'Mostrar senha', onClick: () => this.setState(state => ({ showPassword: !state.showPassword })) },
                                React.createElement("span", { "aria-hidden": "true" }, "\u25C9")))),
                    React.createElement("button", { className: "btn btn-green btn-full pill", disabled: this.state.busy }, this.state.busy ? 'Entrando...' : 'Entrar'),
                    React.createElement("button", { type: "button", className: "btn btn-full pill secondary login-register-button", onClick: this.props.onRegister }, "Cadastrar"),
                    this.state.demoMode && React.createElement("details", { className: "demo-details" },
                        React.createElement("summary", null, "Acesso de demonstra\u00E7\u00E3o"),
                        React.createElement("div", { className: "demo-box" },
                            "claudio@dosesafe.local",
                            React.createElement("br", null),
                            "DoseSafe123!",
                            React.createElement("br", null),
                            React.createElement("br", null),
                            "Uso acad\u00EAmico \u2014 base cl\u00EDnica apenas demonstrativa."))))));
    }
}
